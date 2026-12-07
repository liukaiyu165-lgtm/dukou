# 渡口

从知乎原帖看懂行业分工和踩坑经历。[在线体验](https://liuworks.cn/dukou/)

在网页输入一个行业问题，服务端检索知乎原帖，再由知乎直答整理回复。可以沿同一话题追问，查看本轮原帖、作者与摘录，或从 12 个案例、16 轮看山实录进入实时问答。

## 评委网页

`web/` 包含公网版本的前端、案例与 Python 服务。使用 Python 3.9+ 和已授权的官方知乎 CLI，可在本地运行：

```sh
cd web
DUKOU_ZHIHU_CLI=/path/to/zhihu-cli python3 server.py
```

然后打开 http://127.0.0.1:18746/ 。服务器也支持通过 DUKOU_SECRET_FILE 指定受限凭据文件，密钥由部署者自行配置。每天受理问题的上限默认是 100，可通过 DUKOU_DAILY_QUESTIONS 设置。

## 看山工作台版

`workbench/` 包含行业图、角色与资料页、MCP 工具以及四组回归检查。[本地运行和验证说明](workbench/README.md)。

引用内容保留作者与原帖链接，引用材料的权利归原权利人。
