# 网页版部署与维护

推送到 `web` 分支后，GitHub Actions 会在独立的本地 D1 测试库上验证登录、邀请、练习与密码重置。验证通过后，工作流会应用待执行的 D1 迁移，发布 Worker，再更新两个 Pages 入口。[自动部署配置](../.github/workflows/deploy-web.yml)

## 线上服务

- 学员使用[主入口](https://deutschtrainer.pages.dev/login)登录，也可以使用[备用入口](https://sureasfart-study.pages.dev/login)。
- `web/` 提供前端页面和使用手册。两个 Pages 项目通过 `STUDY` 服务绑定调用同一个 Worker。
- Worker 处理账号、答题和词库请求。D1 数据库 `deutschtrainer-study` 保存题库、账号和学习记录。日常修改题目可直接使用网页里的管理员入口。

## 题库与验证

在本目录运行 `python export_course.py` 可以从仓库里的课程数据重建初始题库和速查表。已有线上数据库的结构或内容变更应写成新的增量迁移。

`test-worker.mjs` 只用于独立的本地 Wrangler 测试实例。工作流会为每次测试创建临时数据库和测试账号，具体命令见自动部署配置。
