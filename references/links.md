# 活动机 / 免费主机链接清单

> 活动会下架、涨价、改配置。这里只记入口和实测过的公开信息，**下单前一定打开页面核实**。
> 新增渠道时注明：日期、入口、实测配置、坑。

## crzhong（铬中智擎，香港 EasyPanel 共享主机）

| pid | 入口 | 备注 |
| --- | --- | --- |
| 498 | https://cloud.crzhong.cn/cart?action=configureproduct&pid=498 | 基准实测主入口 |
| 507 | https://cloud.crzhong.cn/cart?action=configureproduct&pid=507 | 活动配置直链 |
| 508 | https://cloud.crzhong.cn/cart?action=configureproduct&pid=508 | 活动配置直链 |

- 面板地址：`https://<host>:4412/vhost/index.php`（账号 = 主机名）
- 2026-12 实测基准套餐（以 pid=498 一类共享主机为例）：月流量 30G、带宽 2Mbps、5 个绑定域名、
  MySQL ~50M、PHP 5.3–8.3 可切、无 SSH、香港节点免备案。
- 507 / 508 的具体配额与价格以购物车页面实时展示为准。

## 嘿华（cloud.mhjz1.cn，免费专区 EasyPanel 虚拟主机）

| 分区 | 入口 | 备注 |
| --- | --- | --- |
| 免费专区（`fid=13&gid=24`） | https://cloud.mhjz1.cn/cart?fid=13&gid=24 | 含美国 / 香港 EasyPanel 免费版 |

- 2026-12 页面展示规格（`￥0`，常处于已售罄/不定时补货状态，以实时页面为准）：
  - **美国 EasyPanel 免费版**：硬盘 `0.2 GB`、数据库 `50 MB`、共享带宽 `15 M`
  - **香港 EasyPanel 免费版**：硬盘 `0.2 GB`、数据库 `50 MB`、共享带宽 `20 M`
- 同样属于 EasyPanel 虚拟主机体系，可直接配合本仓库 `bin/epanel` 与 `bin/site-sync.py` 使用。

## 其他渠道（按需追加）

只记验证过的入口，不写道听途说的价格：

- （待补）阿里云/腾讯云学生机、新用户活动机
- （待补）其他 EasyPanel/Kangle 面板的香港/境外共享主机
- （待补）免费容器/静态托管（仅适合静态站，不适用本 skill 的 PHP 后端路线）

## 使用提醒

1. 同一客户一个账号，别把多个客户塞进一个面板账号。
2. 开通后第一件事是记录：面板地址、账号、真实 IP、FTP/MySQL 主机、库名、到期时间。
3. 免费/低价机随时可能停服或变更规则，交付即约定「站点 + 数据库 + DNS」三件套可搬迁。
