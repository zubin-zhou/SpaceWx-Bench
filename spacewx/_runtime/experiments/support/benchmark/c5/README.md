# AlphaSolar-Bench C5 跨星风速模型对照 v0.2

保留 v0.1 冻结名单和评价方式。目标为 t+24 小时的当地径向质子风速。方法只看该探测器 t−25 到 t−2 的历史观测，最后一个输入至目标相距 26 个小时。源星旧轨道用于监督训练，目标星仅提供推理输入。两星方向分别计分。对照协议见 [protocol.md](protocol.md)。这是对既有历史档案的回放，1 小时可用性延迟是代理假设。

## 运行

在空目录解压本包。内含原 C5 复现程序 core/、多模型程序、冻结预测及筛选名单。外部实测原件与模型权重不在包中。验证平台为 Python 3.10.19 和 Linux CPU。依赖版本见 requirements.txt，按平台安装对应的 PyTorch。冻结预测复算只需 core/requirements.txt 中的三个依赖。

```sh
python -m pip install -r core/requirements.txt
python -B reproduce.py
```

这会从 NASA SPDF 和 JPL 获取 C5 原件，重建切分、标签和原参照，用冻结预测重算新增方法结果，并以原 C5 评分器核对所有模型在完整集合的成绩。已存在的数据缓存可通过 --data 指定。每次复跑指定空的输出目录。

```sh
python -m pip install -r requirements.txt
python -B reproduce.py --refit --fetch-models --out rebuilt_models
```

第二种模式额外重训源星小模型，调用 [Chronos-Bolt Tiny](https://huggingface.co/amazon/chronos-bolt-tiny/tree/a0e552de83495b5c28c14c71c374f3e33280b340) 和 [Chronos-2](https://huggingface.co/amazon/chronos-2/tree/29ec3766d36d6f73f0696f85560a422f50e8498c) 后比较预测文件字节。程序从 PyPI 取得两份固定 Python 包，并从上述公开库取得权重及配置，校验 SHA-256 后载入。可用 --weights 指向已缓存目录，此时省略 --fetch-models。预训练是否见过这些序列未知。跨平台数值差异可能触发严格字节检查。首次运行需联网，有完整缓存时可离线复跑。

## 结果文件

- 每个 CSV 给出 711 个可出报样本的预测，未提供目标实测值。第三方提交规范见 core/README.md。
- score.json 的 psp、solo 分别表示目标探测器。all 为全部可评分日，complete_history 为输入 24 小时无缺测，no_shared_hour 为不与指定 SuryaBench 四张太阳风表的小时标签交叉的测试子集。分母均按方向报告，不能合并成跨星总排名。区间以目标整轨为单位重采样，未计入源星训练变化。
- [SuryaBench 参照版本](https://huggingface.co/datasets/nasa-ibm-ai4science/Surya-bench-solarwind/tree/20547a25cbd3aaa359e9cda18be913b94c225e7b) 的交叉筛选检查了起报、目标小时及完整 24 小时历史窗。c5_nonoverlap.csv 为沿用的 241 条子集，反映时间交叉敏感性，不代表训练数据、物理事件或预训练完全独立。PSP 的 99 条均来自 2025 年。
- 本包不覆盖 C3、C4 和区域地磁筛查。C5 观测来源见 core/README.md。
