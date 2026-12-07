# 打包与迁移说明

不要直接压缩当前源码目录分发，因为本机生成物可能包含写死路径，尤其是 `.venv`、`.venv-check`、`src/frontend/node_modules` 和缓存目录。

推荐使用打包脚本生成干净分发包：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\package-project.ps1 -CreateArchive
```

打包脚本会排除本机虚拟环境和前端依赖目录。接收方首次启动时，运行 `Start-Project.cmd`，脚本会在目标电脑上重新检测 Python、创建 `.venv`、安装后端和前端依赖。

如果接收方电脑上存在损坏的 Python Launcher，例如 `py.exe` 报 `No installed Pythons found!`，启动脚本会跳过不可用候选，继续尝试可用的 `python` 或 `py -3`。

