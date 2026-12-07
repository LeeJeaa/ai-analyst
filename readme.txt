本文件夹用于存放作品相关素材、源代码、工程配置和典型数据样本。

当前内容包括：
1. src：前端与后端源代码。
2. data：模型配置、典型数据样本、部分处理后的财报/研报样本。
3. scripts：本地开发、启动、停止、依赖安装等辅助脚本。
4. docker-compose.yml：本地服务编排配置。
5. requirements.txt、package.json 等依赖声明文件。
6. start-dev.cmd、stop-dev.cmd、bootstrap-dev.cmd：Windows 下一键启动、停止和初始化脚本。

说明：
本目录已排除 node_modules、dist/build、__pycache__、完整虚拟环境缓存、日志、完整数据集和向量库等不适合提交的中间文件或依赖库。迁移到其他电脑后，请优先查看 03 设计与开发文档中的部署说明。
