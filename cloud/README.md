# Cloudflare 网页版

此目录部署手机网页版。Worker 提供同域 API，D1 保存公共题卡、账号、登录会话和个人学习记录。今日统计使用北京时间。静态页面位于 ../web。每轮最多抽取 100 道基础题，内置速查表随 Worker 发布。管理员可以编辑、增删题卡并创建学员。

## 发布

在此目录运行 npm ci。通过 npx wrangler login 授权后，用 npx wrangler whoami 确认账户。创建名为 deutschtrainer-study 的 D1 数据库，将返回的 database_id 填入 wrangler.jsonc。若数据库已经存在，应复用其 ID。

执行 npx wrangler d1 migrations apply deutschtrainer-study --remote，然后 npx wrangler deploy。迁移只导入 1,077 道可分发的基础题。以后更换代码时继续使用同一数据库。

首次创建管理员时，在本机运行 node bootstrap.mjs bootstrap-admin.sql admin。私下保存其输出的一次性密码，通过 npx wrangler d1 execute deutschtrainer-study --remote --file bootstrap-admin.sql 导入密码摘要，然后删除临时 SQL。从发布的网址登录并设置个人密码。再次发布时无需重建管理员。不要提交临时凭据。

## 本地验证

使用独立的本地 D1 测试状态。用 --local 而非 --remote 应用迁移和测试管理员 SQL，然后启动 npx wrangler dev --local --port 8787。将测试管理员的一次性密码通过环境变量 TRAINER_TEST_PASSWORD 提供给 node test-worker.mjs。测试会修改本地测试账号。

参考表和初始题库可用 python export_course.py 从项目数据重新生成。已发布数据库的改动应另写增量迁移，保留原迁移历史。


## 手机备用入口

Web 版同时使用 https://sureasfart-study.pages.dev/login 和 https://deutschtrainer-study.sureasfart.workers.dev/login 。Pages 发布相同的 web 静态文件，通过 STUDY 服务绑定把 /api/ 请求交给已有 Worker。两者共用账号和学习记录，登录 Cookie 按域名独立保存。更新前端后，在 cloud/pages 目录运行 npx wrangler pages deploy --branch web 以同步静态文件。
