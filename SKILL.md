---
name: rover-vision-skill
description: Generate raster images from text or edit supplied images via the Image Edit API. Use for photo restoration, exposure and color adjustments, cartoon or illustration conversions, combining people from separate photos, and replacing backgrounds.
---

# 图片生成与编辑

命令路径相对于技能目录。输入、临时目录和成品位置按当前工作区约定处理。

## 图改图

已有图片的编辑必须通过 `scripts/image_api.py edit` 调用 **Image Edit API（`/v1/images/edits`）**，模型固定为 **`gpt-image-2.6-sunburst`**。修色、修复、卡通化、多人合照和换背景均走此流程。

**禁止本地抠图和合成**，包括用脚本、图像工具或手工蒙版在本机贴人、拼接、叠加图层和换背景。API 调用失败或指定模型不可用时，报告具体原因，禁止换用其他模型或本地合成作为替代。

上传原图作为第 1 张。用户提供的背景或风格素材作为后续参考图，各图的角色在提示词中明确。编辑任务在同一次请求中说明各项要求。命令见 [API 配置与调用](references/api.md)，构图和提示词见 [照片编辑](references/photo-editing.md)。

## 人像保真

> **保脸提示**
>
> 生成式编辑即使使用蒙版，也可能改变脸型、五官或表情。蒙版用于缩小修改范围，无法锁定像素。用户要求严格保脸时，在处理前简短说明这一点。验收发现脸变了就如实报告。原图、蒙版和编辑条件相同的情况下，避免反复重跑。

写实人像修复、换背景和合照默认保留原有脸型、五官、表情和头部比例。用户要求脸部不动时，回到原照，保护脸颊、下颌、发际线、耳朵及眼镜。换背景时用 API 蒙版保护整个人物，提示词只允许改透明背景。修色与脸部像素原样发生冲突时，以脸部保真为准。

模型可能重绘蒙版保护区。要求脸部原样的任务需要在相同坐标比较保护区的 RGB 像素，并人工核对脸型和各人表情。尺寸变化、像素不一致或人物轮廓失真时，标记为未通过，禁止当作成片交付。验证命令和处置见 [照片编辑](references/photo-editing.md)。

## 文生图

通过 `scripts/image_api.py generate` 提交提示词。用户未指定模型时，从实时模型目录列出候选供用户选择。

## 验收

提交前检查原图方向、参考图角色、提示词和输出路径。出图后看整图，再放大核对人物五官、双手、动作及改动边缘。用新文件名交付，注明实际尺寸和模型，记录最终提示词。发现补绘或明显的五官变化时注明。
