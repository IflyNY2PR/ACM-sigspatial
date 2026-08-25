# Society data: NPP-VIIRS-like nighttime lights V2

本目录收录第二版“类 NPP-VIIRS”年度夜间灯光数据（NPP-VIIRS-like NTL Data Version 2）。当前仓库包含 **2020 年**与 **2021 年**两个全球年度产品，采用 Git LFS 保存 ZIP 压缩包。

![2020 and 2021 global NPP-VIIRS-like nighttime lights](previews/nppviirs-like-v2-2020-2021.png)

## 当前文件

| 年份 | 压缩包 | ZIP 大小 | 内部 GeoTIFF | 投影 |
|---|---|---:|---:|---|
| 2020 | `raw/nppviirs_like_V2_2020.zip` | 82,415,922 bytes | 10,113,341,314 bytes | EPSG:4326 |
| 2021 | `raw/nppviirs_like_V2_2021.zip` | 85,697,228 bytes | 10,115,810,602 bytes | EPSG:4326 |

两个 GeoTIFF 均为单波段 `float32` 全球栅格，尺寸为 80,149 × 31,392，空间范围约为 180°W–180°E、65°S–76°N。压缩包无需完整解压即可通过 GDAL/Rasterio 的 ZIP 虚拟文件系统读取。

## 数据来源

该产品的构建使用了七类输入数据：

1. 重采样后的 Landsat 年尺度 EVI 数据（Annual EVI from Landsat）；
2. 经过过饱和校正和时序校正的 DMSP-OLS 夜间灯光数据（Harmonized DMSP-OLS NTL data）；
3. NPP-VIIRS 月尺度夜间灯光数据（NPP-VIIRS NTL monthly data）；
4. 全球水体日数据（The Global Daily Water Body Dataset）；
5. 第一版“类 NPP-VIIRS”夜间灯光数据（Version 1 NTL data）；
6. 模拟 NPP-VIIRS 夜间灯光数据（SVNTL data）；
7. 实验室定标的 DMSP-OLS 夜间灯光产品（DMSP-OLS RNTL Data）。

数据贡献者为余柏蒗、陈佐旗，数据服务由国家地球系统科学数据中心提供。完整产品覆盖 1992–2025 年，数据 DOI 为 [`10.12009/YRDR.2026.3001.ver1.db`](https://doi.org/10.12009/YRDR.2026.3001.ver1.db)。方法和验证详见论文 [*The 1992–2024 Global NPP-VIIRS-like Nighttime Light Annual Data from Deep Learning Super-Resolution Reconstruction*](https://doi.org/10.34133/remotesensing.0874)。

按照数据发布页的使用声明，成果中应标注“国家地球系统科学数据中心（https://www.geodata.cn）”作为数据来源并按要求引用。该声明不等同于标准开源许可证；再分发和商业使用前应核对数据中心的最新条款。

## 产生与加工方法

研究采用带跳跃连接的超分辨率 Attention U-Net，对 DMSP-OLS 与 NPP-VIIRS 夜间灯光数据进行跨传感器校正。模型包括编码、解码和注意力门残差连接：编码器提取抽象特征，解码器重建高分辨率影像，注意力门用于抑制跳跃连接中的无关信息。

首先由 Landsat EVI 等数据计算 EANTLI，以 2013 年 EANTLI 为输入、同年 NPP-VIIRS 年合成夜间灯光数据为验证目标，训练两套数据之间的关系。随后将 1992–2012 年 EANTLI 依次输入模型，生成对应年份的第二版“类 NPP-VIIRS”数据；2013–2025 年产品则由 NPP-VIIRS 月数据合成为年度产品，从而构成 1992 年以来的连续年度序列。

## 空间参考

- 坐标参考系统：GCS WGS 1984 / EPSG:4326
- 标称空间分辨率：500 m（15 arcsec）；当前文件地理变换约为 0.0044916°
- 单位：nW·cm⁻²·sr⁻¹
- 当前文件分辨率：约 0.0044916°
- 数据类型：单波段 `float32`
- NoData：`-3.4028235e+38`

## 质量说明

研究使用全球 100,000 个随机像元、34,000 个城市和 3,000 个省级区域，对2012年新产品与 NPP-VIIRS 年合成产品进行验证，并单独检查 DMSP-OLS 饱和区域和 NTL 强度分布。

| 验证尺度 | R² | RMSE |
|---|---:|---:|
| 像元 | 0.66 | 2.01 |
| 城市总 NTL | 0.91 | 4,311 |
| 省级总 NTL | 0.93 | 39,225 |
| DMSP-OLS 饱和区域 | 0.54 | 20 |

结果显示，新产品与 NPP-VIIRS 年度产品具有接近 1:1 的关系和相似的强度分布，可与 NPP-VIIRS 夜间灯光数据衔接使用。

## 完整性校验

| 文件 | SHA-256 |
|---|---|
| `nppviirs_like_V2_2020.zip` | `2443968d95956ca3d97765a78e03aa065fbd47ed1cfd63102b7a5ae159230212` |
| `nppviirs_like_V2_2021.zip` | `02db58660c323237f2796275cebba8f62bf04387e0d882519847971961b63a0b` |

## 预览图说明

预览图直接从两个 ZIP 内的 GeoTIFF 顺序降采样生成，没有完整解压原始栅格。两幅图使用相同的 `log1p` 显示变换与颜色范围；该变换只用于可视化，不修改原始文件。

机器可读元数据位于 [`metadata/datasets.json`](metadata/datasets.json)，预览生成脚本位于 [`scripts/generate_preview.py`](scripts/generate_preview.py)。
