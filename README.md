![VideoPostPilot — AI video publishing](assets/banner.png)

# VideoPostPilot · AI视频发布助手

[简体中文](README.zh-CN.md) · [Setup & automation](docs/guide.md) · [Agent skill](skills/video-post-pilot/SKILL.md) · [Contributing](CONTRIBUTING.md)

[![CI](https://github.com/itguyvv/video-post-pilot/actions/workflows/test.yml/badge.svg)](https://github.com/itguyvv/video-post-pilot/actions/workflows/test.yml)
![Python](https://img.shields.io/badge/Python-3.11%2B-245681)
![Status](https://img.shields.io/badge/status-alpha-00796b)
![License](https://img.shields.io/badge/license-MIT-24384b)

**Prepare one video folder for multiple accounts.** Match each cut to a language, keep credits intact when shortening captions, and review every destination before the browser uploads a file.

VideoPostPilot runs locally. The Chinese-language workspace, CLI and MCP tools share a SQLite database. Choose a cloud model, a local model or an external AI agent. Video delivery uses creator websites in a visible browser.

![A real workspace with seven sample targets, an extracted first frame and a reviewed caption](assets/workspace.png)

## Try it

Use Python 3.11+ and Chrome or Edge. From a checkout, in an activated virtual environment:

~~~sh
python -m pip install .
vpp ui
~~~

1. Create a profile under **新建组合** and add an account. Use the exact name displayed on the upload page.
2. Choose **导入作品** and select a video or a folder. For two languages, start with [publish.json](examples/publish.json).
3. Check the extracted frame, text and limits. Configure **AI 模型** or have your agent review the draft through MCP.
4. **打开并上传** can transfer a real file. Confirm the account before opening it. Verify the cover, visibility and final submission in the browser.

## Practice without an account

Choose **离线演练** or run `vpp rehearse`. The isolated browser loads a synthetic form, handles a tour, replaces an editor, verifies both fields and checks a single simulated receipt. The default exercise uses a fixed response. To test real image input, enable vision and run `vpp rehearse --use-model`. [Vision and privacy](docs/guide.md#visual-assistance).

## What works today

| Area | Alpha behavior |
| --- | --- |
| Profiles | Separate account sessions by site and account, per-target language and limits |
| Import | MP4, MOV, WebM and M4V, optional JSON, selected Chinese Markdown and text layouts, first-frame JPEG |
| Review | OpenAI-compatible chat endpoints or external CLI/MCP review, revision checks and protected credits |
| Delivery | Experimental matching of upload fields and title/description controls. Strict submission requires an explicitly installed recipe and CLI confirmation |
| Scheduling | Queue reviewed jobs with installed rules, cancel pending runs and keep a local worker running |
| Recovery | Duplicate checks by file digest and account, manual reconciliation after an uncertain attempt |

![Profile editor with individual account and language settings](assets/profiles.png)

**Website coverage** · WeChat Channels, Kuaishou, Douyin, Bilibili, Xiaohongshu, YouTube, TikTok and Instagram have entry URLs. Live account flows remain unverified. No production submission recipes ship with this alpha. Browser tests use an intercepted local fixture. Screenshots show generated sample media, fictional accounts and example reviews.

## For developers

[Command reference and data boundaries](docs/guide.md) · [Security](SECURITY.md) · [Changes](CHANGELOG.md)

The workspace binds to loopback. Account data stays in a per-user directory. Cloud review sends selected text to the configured endpoint. Optional visual assistance can also send cropped field images. Never commit your working directory or browser profiles.

MIT © itguyvv. Third-party runtime components retain their own licenses.
