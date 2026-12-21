# MagNet `test_a` 训练标签与 RTSW 时间证据

[Run this study in the prepared workspace](../../README.md#run-a-supporting-study)

材料截止 2025-12-31 23:59:59 UTC。拟合截止 2001-06-01 00:00 UTC。版本核查覆盖 `train_a` 1998-02-16 00:00 至 1999-12-31 23:00 UTC 的 16,416 个标签键。论文表 4 将该段相对时间零点绑定到 1998-02-16 00:00 UTC。 [MagNet 论文](https://doi.org/10.1029/2023SW003514)

**训练标签版本门通过。** 从 NOAA NCEI 下载的 `dst1998`、`dst1999` 原件各覆盖 365 天，全部日记录均带 `*` Final 标识。实际文件响应的 `Last-Modified` 分别为 2000-05-08 20:38:17 UTC 和 2001-05-02 17:31:16 UTC，均早于拟合截止。京都 WDC 2001-05-25 第 67 号通告另确认已算出并分发 1999 Final Dst。 [NCEI 档案目录](https://www.ngdc.noaa.gov/stp/space-weather/geomagnetic-data/INDICES/DST/docs/Archive/) · [WDC 通告](https://wdc.kugi.kyoto-u.ac.jp/wdc/news/old/0105.html)

通过 HTTP 206 读取 Zenodo 固定归档的 ZIP 目录及标签成员，校验解压长度和成员 CRC32。按原论文 UTC 零点与 NCEI 文件逐小时联结，16,416 条全部对齐、数值一致。Zenodo API 的固定记录创建与更新均为 2023 年，记录列明公开 ZIP 长度、MD5 及文件 ID。后续完整下载 287,399,979 字节，官方 MD5 一致，整包标签成员与最初核过的标签内容一致。 [机器验收](training-label-provenance.json) · [整包验收](public-completion.json) · [Zenodo v1](https://zenodo.org/records/8197443)

**RTSW 属历史真实业务产品，输入采用档案观测时钟。** MagNet §4.1 指明使用 NOAA SWPC 1998–2020 年 1 分钟原 L1 RTSW，ACE 与 DSCOVR 切换始于 2016 年；1998–1999 训练段和 2001–2004 留出段属于 ACE 时期。NOAA 的 ACE 运行历史记录了 1998 年开始的业务报，以及 MAG 和 SWEPAM 早期运行、质控干预和分钟缺测。ACE Science Center 1998 年运行报告描述发出数据的一般延迟，但这些材料不能证明 MagNet 表每个分钟值在特定历史起报前的实收与版本。按论文 §4.4，Dst 标签键 `h` 的测量窗为约 `[h+30 s, h+1h+30 s)`。 [MagNet NOAA 版本](https://repository.library.noaa.gov/view/noaa/58280/noaa_58280_DS1.pdf#page=5) · [NOAA ACE 运行说明](https://prod-01-alb-www-swpc.woc.noaa.gov/products/ace-real-time-solar-wind) · [ACE 1998 运行报告](https://izw1.caltech.edu/ACE/ASC/DATA/OSS-reports/ACE-OSS-Cumulative.pdf#page=1)

英国地质调查局（BGS）另有 NOAA SWPC 近实时太阳风留档。AlphaSolar 既有时钟核查曾读取 2003-10-29 ACE 磁场和等离子体日表的表头，日表标记于次日生成，未见逐分钟收件字段。该记录不证明 BGS 与 MagNet 逐值相同或逐分钟可用，也不涉及该日的模型评分。此既有时钟接触由外测协议另行登记。 [BGS 资料取得说明](https://doi.org/10.1029/2022SW003098) · [BGS 数据登记](https://webservices.bgs.ac.uk/accessions/items/172549)
