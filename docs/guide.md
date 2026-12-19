# Setup and automation · 使用与自动化

## Install

Clone and create a Python 3.11+ virtual environment. On Linux install the distribution's Python Tk package for native file dialogs or paste paths into the UI. Chrome or Edge is required for the publishing browser. As an alternative, install Chromium via the Playwright CLI.

~~~sh
git clone https://github.com/itguyvv/video-post-pilot.git
cd video-post-pilot
python -m venv .venv
~~~

Activate with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on macOS/Linux.

~~~sh
python -m pip install .
vpp ui
~~~

Keep the terminal open while using the workspace. Use Ctrl+C after closing publishing browsers. Use a new VPP_HOME for a separate test database. FFmpeg on PATH is preferred, with imageio-ffmpeg as fallback.

## Review · 三种审核方式

- **external** · Configure an MCP client with command `vpp` and args `["mcp"]`, or use the CLI below. The caller reviews the draft and supplies title, body and note. This is a trusted integration boundary. Closing the agent stops new reviews.
- **local** · Enter a loopback base URL such as `http://127.0.0.1:11434/v1` or `http://127.0.0.1:1234/v1` and the loaded model name. The model must return JSON.
- **cloud** · Set VPP_API_BASE and VPP_API_KEY in the launching environment. Enter the identical HTTPS base URL and model in the interface. The default trusted base is https://api.openai.com/v1. The app appends /chat/completions. No fallback to a different provider.

本机和云端审核都会提交组合名、平台、语言、文案、署名及字数约束，响应须包含 ok、title、body、note。通过的模型结果会覆盖当前草稿，上传前可查看和修改。外部审核方可读取全部组合的文案，须由可信客户端接入。

## CLI

Create profiles in the UI first. Replace placeholders with returned IDs and current revisions. Each update increments the revision.

~~~sh
vpp profiles
vpp import ./episode --profile PROFILE_ID
vpp list
vpp brief JOB_ID
vpp review JOB_ID --rev 1
vpp open JOB_ID --rev 2 --allow-upload
~~~

For external review, replace the review command with the following in a POSIX shell. review.json must contain title, body and note as UTF-8 strings.

~~~sh
vpp review JOB_ID --rev 1 --external < review.json
~~~

PowerShell users can run `cmd /c "vpp review JOB_ID --rev 1 --external < review.json"`. A successful review enables browser handoff. The open command waits for browser closure. If interrupted, check the creator dashboard before marking any result. Only after closing all related windows can a stuck running task be marked unknown using `vpp recover JOB_ID --rev REV --browser-closed`.

## Media

Only the selected folder's top level is scanned. Names containing 英文, 双语, 海外 or an en token route to English. Name other files as Chinese cuts or specify the mapping in [publish.json](../examples/publish.json). Keep filenames relative and in the same folder. Use required for protected lines. Set account limits in the UI. Counts are Unicode code points and may differ from website counters. The same file digest, platform and account reuse a draft. A new import will not overwrite that draft.

## Local scheduling · 本机排期

After reviewing the exact draft, install and test a site recipe as described below. In the workspace choose 定时发布. Alternatively run the following with a future ISO 8601 timestamp including the timezone offset. Scheduling authorizes a real upload and submission.

~~~sh
vpp schedule JOB_ID --rev REV --at "2030-01-01T19:00:00+08:00" --allow-upload --confirm-submit
vpp worker
~~~

Keep the UI process or worker running on an awake, logged-in desktop. Use vpp list to check revisions and vpp cancel JOB_ID --rev REV to cancel before execution. The service checks every five seconds when idle and processes one job at a time per worker. Separate processes share the queue. The window closes 15 minutes after the scheduled time, including upload time. Choose media and network conditions accordingly.

初始网页加载超时、临时断网以及 502、503、504 最多重试两次。登录验证、规则变化、可见性不一致或未知回执需要人工核查。关闭进程后不会自行唤醒系统。重启时不会重新提交已经开始执行的任务。已进入 running 的中断任务需先核实，再使用 recover。

## Strict submission · 自动提交的条件

The normal UI leaves final publication to the operator. The separate CLI submit path requires local verified selectors at VPP_HOME/recipes/SITE.json, where SITE matches the UI label. This directory defaults to ~/.video-post-pilot/recipes. A media folder cannot enable submission. The following illustrates a **test fixture only**.

~~~json
{
  "account": "#account",
  "video": "#video",
  "title": "#title",
  "body": "#body",
  "ready": "#ready",
  "visibility": "#visibility",
  "visibilityText": "Private",
  "useDefaultCover": true,
  "submit": "#submit",
  "receipt": "#receipt"
}
~~~

Use a file input selector named cover instead of useDefaultCover to supply the first frame. The ready marker must uniquely indicate a completed upload, and receipt must become visible with text only after submission. Test with private content and authorized accounts. Sites with multi-step forms or mobile-only cover tools require separate development.

Only when you intend to submit, use `vpp submit JOB_ID --rev REV --allow-upload --confirm-submit`. A failed or uncertain attempt exits with status 6 after the browser task returns. Never automatically retry. Check the website before resetting the job.

网页自动提交要求本机有与实际页面匹配的规则。账号、标题、描述、可见性、就绪标记和回执都需要逐项核对。未知状态先在平台查证，避免重复发布。
