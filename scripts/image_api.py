#!/usr/bin/env python3
"""Configure, list models, generate, or edit via an OpenAI-compatible Images API."""

import argparse
import base64
import binascii
import getpass
import json
import os
from pathlib import Path
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener, getproxies
from uuid import uuid4

from output_file import save_bytes

EDIT_MODEL = "gpt-image-2.6-sunburst"
FORMATS = {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp"}
KEY_NAMES = ("OPENAI_API_KEY", "OPENAI_IMAGE_API_KEY", "CUSTOM_IMAGEGEN_API_KEY")
URL_NAMES = ("AI_BASE_URL", "OPENAI_IMAGE_BASE_URL", "OPENAI_BASE_URL", "CUSTOM_IMAGEGEN_BASE_URL")
MAX_RESPONSE = 100 * 1024 * 1024
MAX_INPUT = 50 * 1024 * 1024


class CommandError(Exception):
    pass


def config_paths():
    root = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config").expanduser()
    current = root / "custom-image" / ".env"
    legacy = root / "custom-imagegen" / ".env"
    return current, legacy


def config_path(args, writing=False):
    current, legacy = config_paths()
    override = args.config or os.getenv("CUSTOM_IMAGE_CONFIG")
    if override:
        return Path(override).expanduser()
    if writing or current.is_file():
        return current
    return Path(os.getenv("CUSTOM_IMAGEGEN_CONFIG") or legacy).expanduser()


def read_env(path, required=False):
    try:
        contents = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        if required:
            raise
        return {}
    values = {}
    for number, line in enumerate(contents.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        name, separator, value = line.removeprefix("export ").partition("=")
        if not separator:
            raise CommandError(f"{path}: invalid configuration line {number}")
        value = value.strip()
        if len(value) > 1 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        values[name.strip()] = value
    return values


def first_value(values, names):
    return next((values[name].strip() for name in names if values.get(name, "").strip()), "")


def normalize_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme not in ("https", "http") or not parsed.hostname or parsed.username
        or parsed.password or parsed.query or parsed.fragment or any(c.isspace() for c in url)):
        raise CommandError("Use an HTTP(S) provider base URL without credentials or query parameters.")
    path = parsed.path.rstrip("/")
    if not path.endswith("/v1"):
        path += "/v1"
    return urlunsplit((parsed.scheme, parsed.netloc, path, "", ""))


def load_config(args):
    path = config_path(args)
    values = read_env(path)
    key = (first_value(os.environ, ("CUSTOM_IMAGE_API_KEY", "CUSTOM_IMAGEGEN_API_KEY"))
           or first_value(values, KEY_NAMES) or first_value(os.environ, KEY_NAMES))
    url = (first_value(os.environ, ("CUSTOM_IMAGE_BASE_URL", "CUSTOM_IMAGEGEN_BASE_URL"))
           or first_value(values, URL_NAMES) or first_value(os.environ, URL_NAMES))
    if not key or not url:
        raise CommandError(f"API key and base URL are required. Run configure or supply --config. Checked {path}")
    return key, normalize_url(url), str(path) if path.is_file() else "environment"


def configure(args):
    destination = config_path(args, writing=True)
    values = read_env(config_path(args))
    if args.from_env_file:
        values.update(read_env(args.from_env_file.expanduser(), required=True))
    url = args.base_url or first_value(values, URL_NAMES)
    key = first_value(values, KEY_NAMES)
    if args.api_key_env:
        key = os.getenv(args.api_key_env, "").strip()
        if not key:
            raise CommandError(f"Environment variable {args.api_key_env} is empty or absent.")
    if not (args.from_env_file or args.api_key_env):
        if not sys.stdin.isatty():
            raise CommandError("Use configure in a terminal, --from-env-file, or --api-key-env.")
        url = input(f"Provider base URL [{url}]: ").strip() or url
        key = getpass.getpass("API key (Enter to use the current key): ").strip() or key
    if not key or not url or "\r" in key or "\n" in key:
        raise CommandError("A single-line API key and a base URL are required.")
    url = normalize_url(url)
    save_bytes(destination, f"OPENAI_API_KEY={key}\nAI_BASE_URL={url}\n".encode(), replace=True)
    print(json.dumps({"config": str(destination), "api_host": urlsplit(url).hostname, "api_key": "set"}))


def check(args):
    _, url, source = load_config(args)
    print(json.dumps({"config": source, "api_host": urlsplit(url).hostname, "api_key": "set"}))


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def opener(redirect=False):
    proxies = {name: url for name, url in getproxies().items()
               if name in ("http", "https") and url.lower().startswith(("http://", "https://"))}
    handlers = [ProxyHandler(proxies)]
    if not redirect:
        handlers.append(NoRedirect())
    return build_opener(*handlers)


def fetch(request, timeout, key="", submitting=False, redirect=False):
    try:
        with opener(redirect).open(request, timeout=timeout) as response:
            result = response.read(MAX_RESPONSE + 1)
            if len(result) > MAX_RESPONSE:
                raise CommandError("API response exceeded 100 MiB.")
            return result
    except HTTPError as error:
        try:
            value = json.loads(error.read(8192))
            details = value.get("error", {})
            message = details.get("message", "") if isinstance(details, dict) else ""
            message = str(message).replace(key, "<redacted>") if key else str(message)
        except (ValueError, AttributeError):
            message = ""
        request_id = error.headers.get("x-request-id", "")
        suffix = f" Request ID {request_id}." if request_id else ""
        if submitting and error.code >= 500:
            suffix += " The provider may have processed the request. Check its status before resubmitting."
        raise CommandError(f"HTTP {error.code}{suffix} {message[:500]}".strip()) from None
    except (TimeoutError, URLError, OSError) as error:
        status = " The provider may have processed the request. Check its status before resubmitting." if submitting else ""
        raise CommandError(f"Transport error ({type(error).__name__}).{status}") from None


def api(url, key, timeout, body=None, content_type="application/json"):
    request = Request(url, data=body, headers={
        "Authorization": f"Bearer {key}", "Content-Type": content_type, "Accept": "application/json",
    })
    try:
        result = json.loads(fetch(request, timeout, key, submitting=body is not None))
    except (UnicodeError, json.JSONDecodeError):
        raise CommandError("Provider returned invalid JSON.") from None
    if not isinstance(result, dict):
        raise CommandError("Provider response must be a JSON object.")
    return result


def model_ids(url, key, timeout):
    entries = api(url + "/models", key, timeout).get("data")
    if not isinstance(entries, list):
        raise CommandError("Models response did not contain a data list.")
    ids = sorted({entry["id"] for entry in entries
                  if isinstance(entry, dict) and isinstance(entry.get("id"), str)
                  and entry["id"].startswith("gpt-image-")})
    if not ids:
        raise CommandError("The provider listed no GPT Image model IDs.")
    return ids


def models(args):
    key, url, _ = load_config(args)
    print(json.dumps({"models": model_ids(url, key, args.timeout),
                      "source": "provider catalog", "edit_status": "not checked by this query"}, indent=2))


def image_format(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise CommandError("Expected a PNG, JPEG, or WebP image.")


def attachment(path, mask=False):
    with path.open("rb") as handle:
        data = handle.read(MAX_INPUT + 1)
    if len(data) > MAX_INPUT:
        raise CommandError(f"Input image exceeds 50 MiB: {path}")
    format_name = image_format(data)
    if mask and format_name != "png":
        raise CommandError("The edit mask must be a PNG with an alpha channel.")
    return data, format_name


def multipart(fields, attachments):
    boundary = "image-" + uuid4().hex
    parts = []
    for field, value in fields.items():
        parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"\r\n\r\n'.encode(),
                      str(value).encode("utf-8"), b"\r\n"])
    for number, (field, data, format_name) in enumerate(attachments, 1):
        parts.extend([f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
                      f'filename="input-{number}.{format_name}"\r\nContent-Type: {FORMATS[format_name]}\r\n\r\n'.encode(),
                      data, b"\r\n"])
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def decode_item(item, timeout):
    if not isinstance(item, dict):
        raise CommandError("Provider returned an invalid image entry.")
    if item.get("b64_json"):
        try:
            return base64.b64decode(item["b64_json"], validate=True)
        except (binascii.Error, TypeError, ValueError):
            raise CommandError("Provider returned invalid base64 image data.") from None
    url = item.get("url")
    if isinstance(url, str) and urlsplit(url).scheme in ("https", "http"):
        return fetch(Request(url), timeout, redirect=True)
    raise CommandError("Provider image entry did not include data or a download URL.")


def output_paths(args):
    path = args.out
    suffix = path.suffix.lower().removeprefix(".")
    allowed = {args.output_format, "jpg"} if args.output_format == "jpeg" else {args.output_format}
    if suffix and suffix not in allowed:
        raise CommandError("Output filename extension must match --output-format.")
    if not suffix:
        path = path.with_suffix("." + args.output_format)
    if args.n == 1:
        return [path]
    return [path.with_stem(f"{path.stem}-{index}") for index in range(1, args.n + 1)]


def render(args):
    prompt = args.prompt_file.read_text(encoding="utf-8-sig") if args.prompt_file else args.prompt
    if not prompt.strip() or not args.model.startswith("gpt-image-"):
        raise CommandError("A nonblank prompt and an exact GPT Image model ID are required.")
    paths = output_paths(args)
    inputs = getattr(args, "image", [])
    mask = getattr(args, "mask", None)
    input_paths = {source.resolve() for source in [*inputs, mask, args.prompt_file] if source}
    for path in paths:
        if path.resolve() in input_paths:
            raise CommandError(f"Output cannot overwrite an input: {path}")
        if path.exists() and not args.force:
            raise CommandError(f"Output exists: {path}")
    editing = args.command == "edit"
    endpoint = "/images/edits" if editing else "/images/generations"
    fields = {"model": args.model, "prompt": prompt.strip(), "size": args.size,
              "quality": args.quality, "output_format": args.output_format, "n": args.n}
    files = []
    field = "image" if len(inputs) == 1 else "image[]"
    for path in inputs:
        files.append((field, *attachment(path)))
    if mask:
        files.append(("mask", *attachment(mask, mask=True)))
    if sum(len(data) for _, data, _ in files) > MAX_RESPONSE:
        raise CommandError("The combined image inputs exceed 100 MiB.")
    if args.dry_run:
        print(json.dumps({"endpoint": "/v1" + endpoint, **fields, "images": list(map(str, inputs)),
                          "mask": str(mask) if mask else None, "outputs": list(map(str, paths))},
                         ensure_ascii=False, indent=2))
        return
    key, url, _ = load_config(args)
    if args.model not in model_ids(url, key, min(30, args.timeout)):
        raise CommandError("The selected model is absent from the current provider catalog. Run models.")
    body, content_type = multipart(fields, files) if editing else (json.dumps(fields).encode(), "application/json")
    print(f"Submitting {args.command} to {urlsplit(url).hostname} using {args.model}.", file=sys.stderr)
    response = api(url + endpoint, key, args.timeout, body, content_type)
    items = response.get("data")
    if not isinstance(items, list) or len(items) != len(paths):
        raise CommandError(f"Provider returned an unexpected image count. Expected {len(paths)}.")
    images = [decode_item(item, args.timeout) for item in items]
    for image in images:
        if image_format(image) != args.output_format:
            raise CommandError("Provider returned a different format from the requested output format.")
    for path, image in zip(paths, images):
        save_bytes(path, image, args.force)
        print(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, function in (("configure", configure), ("check", check), ("models", models),
                           ("generate", render), ("edit", render)):
        command = commands.add_parser(name)
        command.add_argument("--config")
        command.set_defaults(function=function)
        if name == "configure":
            command.add_argument("--from-env-file", type=Path)
            command.add_argument("--base-url")
            command.add_argument("--api-key-env")
        if name in ("models", "generate", "edit"):
            command.add_argument("--timeout", type=int, default=30 if name == "models" else 240)
        if name in ("generate", "edit"):
            prompt = command.add_mutually_exclusive_group(required=True)
            prompt.add_argument("--prompt")
            prompt.add_argument("--prompt-file", type=Path)
            command.add_argument("--size", default="1024x1024")
            command.add_argument("--quality", choices=("auto", "low", "medium", "high"), default="medium")
            command.add_argument("--output-format", choices=tuple(FORMATS), default="png")
            command.add_argument("--n", type=int, choices=range(1, 11), default=1, metavar="1-10")
            command.add_argument("--out", type=Path, required=True)
            command.add_argument("--force", action="store_true")
            command.add_argument("--dry-run", action="store_true")
        if name == "generate":
            command.add_argument("--model", required=True)
        if name == "edit":
            command.add_argument("--model", choices=(EDIT_MODEL,), default=EDIT_MODEL)
            command.add_argument("--image", type=Path, action="append", required=True)
            command.add_argument("--mask", type=Path)
    args = parser.parse_args()
    if getattr(args, "timeout", 1) < 1:
        parser.error("--timeout must be positive")
    try:
        args.function(args)
    except (CommandError, OSError, ValueError) as error:
        parser.exit(1, f"Error: {error}\n")


if __name__ == "__main__":
    main()
