# API 配置与调用

`image_api.py` 只用 Python 标准库。 `check` 查看配置是否齐备，`models` 读取实时模型目录，`generate` 提交文字，`edit` 按输入次序上传原图及参考图到 Image Edit API（`/v1/images/edits`）。编辑模型固定为 `gpt-image-2.6-sunburst`，命令会校验此模型。两种渲染命令都接受 `--dry-run` 来离线查看参数和输出路径。

## 配置

加载顺序为 `--config`、`CUSTOM_IMAGE_CONFIG`、`~/.config/custom-image/.env`，随后查找 `CUSTOM_IMAGEGEN_CONFIG` 或 `~/.config/custom-imagegen/.env`。支持 `XDG_CONFIG_HOME`，兼容已有的 `AI_BASE_URL` 和 `OPENAI_API_KEY`。 `CUSTOM_IMAGE_BASE_URL` 与 `CUSTOM_IMAGE_API_KEY` 可覆盖通常的配置。交互输入密钥由终端隐藏，配置和成品默认以当前用户权限写入。配置文件放在技能目录外。

```bash
python3 /path/to/rover-vision-skill/scripts/image_api.py check
python3 /path/to/rover-vision-skill/scripts/image_api.py models
python3 /path/to/rover-vision-skill/scripts/image_api.py configure
python3 /path/to/rover-vision-skill/scripts/image_api.py configure --from-env-file /path/to/existing.env
```

已配置好时直接使用。`configure` 每次默认写入新技能的配置路径。可以通过 `--base-url` 与 `--api-key-env VARIABLE_NAME` 配置，命令行只传变量的名称。 `models` 的结果表示目录列出了该模型，编辑能力和权限以实际提交成功为准。本机已用 `gpt-image-2.6-sunburst` 分别实测生成和双图编辑。

## 调用

```bash
python3 /path/to/rover-vision-skill/scripts/image_api.py generate \
  --model gpt-image-2.6-sunburst --prompt '竖版上海夜景水彩插画' \
  --size 1024x1536 --quality medium --out output/shanghai-watercolor.png

python3 /path/to/rover-vision-skill/scripts/image_api.py edit \
  --model gpt-image-2.6-sunburst --image portrait.jpg --image skyline.jpg \
  --prompt-file edit-prompt.txt --size 1024x1536 --quality high --out output/shanghai-portrait.png
```

`--image` 可以重复。第 1 张是主要编辑对象，其余按提示词的编号解释。模型支持局部蒙版时，用与第 1 张尺寸相同的带透明通道 PNG 传给 `--mask`。透明区指定需要编辑的位置。蒙版提供编辑指引，模型可能重绘保护区。要求保留原照像素时，按 [严格保留原照脸部](photo-editing.md#严格保留原照脸部) 验收。 `--n` 支持一个请求返回多个版本，具体数量取决于供应商。API 可能按模型策略调整尺寸，交付前以实际文件为准。 [OpenAI 图片编辑接口](https://developers.openai.com/api/docs/guides/image-generation)

编辑或生成提交后若发生超时、连接中断或服务端故障，先查看是否已经生成结果或出现扣费。CLI 的渲染请求只提交一次，长耗时调用在宿主设有短进程期限时用可等待的后台任务执行。
