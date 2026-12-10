# 网页版部署与维护

推送到 `web` 分支后，GitHub Actions 会在独立的本地 D1 测试库上验证登录、邀请、练习与密码重置。验证通过后，工作流会应用待执行的 D1 迁移，发布 Worker，再更新两个 Pages 入口。[自动部署配置](../.github/workflows/deploy-web.yml)

## 线上服务

- 学员使用[主入口](https://deutschtrainer.pages.dev/login)登录，也可以使用[备用入口](https://sureasfart-study.pages.dev/login)。
- `web/` 提供前端页面和使用手册。两个 Pages 项目通过 `STUDY` 服务绑定调用同一个 Worker。
- Worker 处理账号、答题和词库请求。D1 数据库 `deutschtrainer-study` 保存题库、账号和学习记录。日常修改题目可直接使用网页里的管理员入口。

## 题库与验证

在本目录运行 `python export_course.py` 可以从仓库里的课程数据重建初始题库和速查表。已有线上数据库的结构或内容变更应写成新的增量迁移。

`python import_wordhoard.py` 从随库的 A1–B2 筛选表、英文释义和名词数据重建 0004 迁移。使用 `--archive wordhoard-csv-v0.1.0.zip` 可校验官方发布包并重新提取筛选表。表中保留原始大小写、词性和等级。练习采用核对过冠词的名词，复数题另要求两份词形数据有一致答案。独立编写英文释义的词条可用于双向练习。

`test-worker.mjs` 只用于独立的本地 Wrangler 测试实例。工作流会为每次测试创建临时数据库和测试账号，具体命令见自动部署配置。
