# 德语名词数据来源

`nouns.csv` 收录了 39 个常用名词。德语词条、名词的性和复数形式来自 Gregor Weichbrodt（gambolputty）及项目贡献者维护的 german-nouns。该项目从德语维基词典贡献者编辑的词条中提取语法信息。每个词条的编辑历史可在德语维基词典对应页面查阅。[项目说明](https://github.com/gambolputty/german-nouns) · [上游 CSV](https://github.com/gambolputty/german-nouns/blob/main/german_nouns/nouns.csv) · [德语维基词典](https://de.wiktionary.org/)

本项目选取普通名词记录，取其词目、性和主格复数，另写英文提示并统一列名。每个词可练习带定冠词的单数、带定冠词的复数、只填冠词和只填复数。下载的原始 CSV 的 SHA-256 为 `7b34ca76bb753fa5d3d2b683ecc987824ae874b375ac999a797074fafba2768e`。

上游数据及本项目改编的名词 CSV 均采用 Creative Commons Attribution-ShareAlike 4.0 International（CC BY-SA 4.0）。再分发时请保留署名、来源、许可及修改说明，对数据的改编也依相同许可分享。[上游许可](https://github.com/gambolputty/german-nouns/blob/main/LICENSE) · [许可全文](https://creativecommons.org/licenses/by-sa/4.0/legalcode)

`german_nouns_source.zip` 保存了上述指纹对应的完整原始 CSV，共 102,444 行。独立词形库合并同形词条的可接受答案，冠词取自性别字段，裸复数取自主格复数与强变化列。词缀、仅有复数的词条和缺少相应词形的记录不会生成对应的单数提示题。共 92,260 个词头可生成练习，含 92,210 道冠词题及 79,232 道复数题。该词形题库改编自同一数据，亦按 CC BY-SA 4.0 分享。
