---
name: lowcost-junk-deploy
description: >
  低成本破烂部署（low-cost junk deployment）：用免费/低价活动机（crzhong 的 EasyPanel 香港
  虚拟主机等）给预算紧张的客户交付 PHP 站点和 JSON API。当需要领免费主机、绑域名、通过 FTP
  传站点、建 MySQL 表、签证书并上传、判断这类主机能不能跑某个后端，或做低成本 FDE 交付时使用。
  关键词：crzhong、EasyPanel、虚拟主机、免费主机、共享主机、epanel、FTP 部署、证书上传。
---

# 低成本破烂部署

用免费/低价活动主机给预算有限的客户交付「能跑、能交付、能搬走」的 PHP 站点与 API。
核心不是把破烂机吹成云服务器，而是**把边界说清楚，把上线和运维流程固定下来**。

实证基准环境：crzhong 香港 EasyPanel 共享虚拟主机（Kangle 面板），2026-12 实测。

## 0. 先判断：这活该不该用破烂机

**适合**

- 企业官网、落地页、活动页、博客（Typecho/WordPress 这类 PHP 程序）
- 低频 CRUD 后台、内部小工具、表单收集
- 简单 JSON API：PHP + PDO/MySQL，几十 QPS 以内
- 客户预算极低、能接受「随时可能停服、数据要能整体搬走」

**不适合**

- 常驻进程、队列/worker、WebSocket、长连接
- 需要 `exec`、ffmpeg/ImageMagick CLI、Redis 服务端、消息队列
- 高并发、大文件、视频、下载站（2Mbps / 30G 月流量顶不住）
- 需要 SSH 调试、CI/CD 部署、后台跑脚本的项目
- 客户数据只有这一份、不能接受突然停服

原因是硬边界：**无 SSH、PHP `exec` 被禁、只有面板 + FTP + MySQL**。
但注意：**PHP + MySQL 是完整后端**，写接口、连库、返回 JSON 都没问题，别把「共享主机」误判成「只能放静态页」。

## 1. 拿机器

活动/购物车直链（打开后按页面选配置，价格和库存以页面为准）：

| 入口 | 链接 |
| --- | --- |
| crzhong pid=498 | https://cloud.crzhong.cn/cart?action=configureproduct&pid=498 |
| crzhong pid=507 | https://cloud.crzhong.cn/cart?action=configureproduct&pid=507 |
| crzhong pid=508 | https://cloud.crzhong.cn/cart?action=configureproduct&pid=508 |
| 嘿华 免费专区（fid=13&gid=24） | https://cloud.mhjz1.cn/cart?fid=13&gid=24 |

更多渠道和实测记录维护在 [`references/links.md`](references/links.md)。
活动会下架、涨价、改配置，**下单前先打开核实**，别照抄历史笔记里的价格。

开通后拿到：面板地址 `https://<host>:4412/vhost/index.php`、账号（通常等于主机名）、密码、
FTP/MySQL 主机。**一个客户一个账号**，不要共用，方便交接和停机隔离。

## 2. 内置工具链（零软链、开箱即用）

本 skill 已把核心 CLI（`easypanel_cli/`，源自 MIT 开源项目
`https://github.com/connectedGraph/easypanel-cli`）与全部辅助脚本直接放在仓库内，
基于 Python 3.8+ 标准库运行，**不依赖外部仓库或软链接**（命令均在 skill 根目录执行）：

- `bin/epanel` — 面板 / SSL / 域名 / FTP / MySQL / PHP / 伪 Shell
- `bin/site-sync.py` — 整站递归 FTP 增量同步
- `bin/dns-auth.sh` & `bin/dns-cleanup.sh` — DNSPod DNS-01 证书钩子
- `bin/renew-and-deploy.sh` — 证书续期并自动上传到 EasyPanel

可选外部依赖（按需安装）：

- 若使用 `bin/epanel sql` 操作 MySQL，需安装 `pymysql`（`pip install pymysql` 或 `pip install ".[mysql]"`）
- 若使用 DNSPod 自动签/续 Let's Encrypt 证书，需安装 `certbot` 与官方 `tccli`（`pip install certbot tccli`）并配置 `~/.tccli/default.credential`
- 若希望全局直接输入 `epanel`，可在根目录执行 `pip install .`

## 3. 建 profile

```bash
bin/epanel config add <client> \
  --url "https://<host>:4412/vhost/index.php" \
  --user "<账号>" \
  --ftp-host "<真实IP>" --db-host "<真实IP>" --db-name "<账号>"
bin/epanel config use <client>
bin/epanel status
```

- 密码走交互提示，或设置环境变量 `EP_PASSWORD=...`；配置存 `~/.config/easypanel-cli/config.json`（0600）。
- **FTP/MySQL 主机建议填真实 IP**：若本地代理/TUN（如 Clash/mihomo fake-IP 模式）把面板域名解析到
  `198.18.x.x` 假 IP，会导致 FTP 连接被拒、MySQL 连不上。域名解析也同样建议直指真实 IP。

## 4. 绑域名

```bash
bin/epanel domain list
bin/epanel domain add <domain> --dir wwwroot/<子目录>
```

DNS 侧加 A 记录指向主机真实 IP（CNAME 到面板别名也行，但 FTP/证书验证用真实 IP 更稳）。
绑定后立刻验证落到正确目录：

```bash
curl -sI http://<domain> | head -1
```

## 5. 传站点

单文件、改配置：

```bash
bin/epanel ftp put ./config.php /wwwroot/site/config.php
bin/epanel ftp get /wwwroot/site/config.php ./config.php
bin/epanel shell -c "ls /wwwroot/site"
```

整站（递归、只传变了的文件）：

```bash
bin/site-sync.py ./dist /wwwroot/site
bin/site-sync.py ./dist /wwwroot/site --dry-run
bin/site-sync.py ./dist /wwwroot/site --delete
```

- 默认跳过 `.git`、`node_modules`、`__pycache__`、编辑器临时文件。
- `--delete` 会删远端多余文件，默认关闭，先 `--dry-run` 看一眼。
- 本地构建好再传；主机上没有构建环境。

## 6. 后端：PHP + MySQL 工具链

PHP 的请求/响应模型就是标准后端，不需要框架也能交付：

- 入口 `api.php`：`header('Content-Type: application/json; charset=utf-8')`，
  `PDO` 连 MySQL，`json_encode()` 返回，`try/catch` 兜底 500。
- 路由用 `?action=xxx` 或 `PATH_INFO`；CORS 按客户前端域名白名单，别图省事 `*`。
- 小数据量可用 SQLite（`pdo_sqlite`），省得管库；MySQL 更适合多表/并发写。
- **一个账号一个库**，库名通常等于账号 ID（以面板/开通信息为准）。建表/改表：

  ```bash
  bin/epanel sql query "show tables"
  bin/epanel sql exec "create table if not exists notes (id int primary key auto_increment, body text)"
  ```

- 不要假设能跑 composer、npm、构建脚本（无 SSH）。单文件或手写 `include` 最稳。
- 安全基线：密码 `password_hash()`；SQL 全用 prepared statement；
  上传目录禁止执行 PHP（`.htaccess` 或面板规则）；错误信息别回显堆栈。

不可用：常驻进程、WebSocket、`exec`、定时跑二进制、Redis 服务端、消息队列。
面板的「计划任务」只能 GET 一个 URL，可以当 keepalive/触发钩子，别当 cron 跑脚本。

## 7. 证书

面板 SSL 是**账号级**：一张证书覆盖该账号下所有绑定域名。

```bash
# 单域（推荐：别把主域/泛域名私钥放进共享主机）
DNS_ZONE=<主域名> certbot certonly --manual --preferred-challenges dns \
  --manual-auth-hook   bin/dns-auth.sh \
  --manual-cleanup-hook bin/dns-cleanup.sh \
  -d <domain>

# 多域一起签（必须都放进 SAN，否则没覆盖的域名会证书不匹配）
DNS_ZONE=<主域名> certbot certonly ... -d a.example.com -d b.example.com
```

> 若签发根域名（仅一级点号如 `example.com`），`DNS_ZONE` 可省略；子域名需指定 `DNS_ZONE`（Apex 域名）。
> 不使用 DNSPod 也可换用任意 `acme.sh` / DNS 插件签出 `fullchain.pem` 与 `privkey.pem`。

上传并启用：

```bash
bin/epanel ssl upload /etc/letsencrypt/live/<domain>/fullchain.pem \
                      /etc/letsencrypt/live/<domain>/privkey.pem
bin/epanel ssl https on
bin/epanel ssl http2 on
bin/epanel restart
```

验证：

```bash
curl -sI https://<domain> | head -1
echo | openssl s_client -connect <domain>:443 -servername <domain> 2>/dev/null \
  | openssl x509 -noout -subject -dates
```

续期不会自动传到面板。可用内置脚本一键续期并上传，或给客户设 90 天日历提醒，续期后用上面的 openssl 命令复验：

```bash
bin/renew-and-deploy.sh <domain> --zone <主域名> --profile <client>
```

## 8. 交付清单（缺一项都算没交付）

- **备份**：面板备份 + 定期把库和站点目录拉回本地/客户自己的存储；
  不把唯一副本留在主机上（共享主机随时可能停）。
- **配额表写进交付说明**：月流量 30G、带宽 2Mbps、域名 5 个、MySQL ~50M、
  PHP 5.3–8.3（面板可切）、无 SSH。数字以开通时的套餐页为准。
- **续期归属**：证书 90 天、域名年付，写清谁负责、怎么续。
- **独立账号**：面板/FTP/MySQL 密码交给客户一份，自己留一份。
- **访问说明**：香港节点免备案，但大陆访问有延迟和波动，提前讲清楚。
- **搬迁预案**：站点目录 + 数据库导出 + DNS 记录，三样能拿走就能搬。

## 9. 坑（都是踩过的）

1. **中文 IDN 域签不了 ACME**：部分 DNS 服务商（含 DNSPod）不会为 `_acme-challenge.xn--...` 发布 TXT，
   LE 报 `No TXT record found`。用 ASCII 别名签证书，中文域只跑 HTTP 或上 CDN。
2. **代理/TUN fake-IP**：域名被解析成 `198.18.x.x` → FTP/MySQL 全挂。
   profile 里写真实 IP，或给该域名加 DIRECT 规则。
3. **面板 SSL 是账号级**：换单域证书会让同账号其他域名证书不匹配。
4. **切 PHP 版本后要 `bin/epanel restart`**，否则还是旧进程。
5. **面板「Shell/文件管理」不是终端**：那个页面实际是备份还原。
6. **面板无 CSRF、无 API key**：账号密码就是全部凭据。配置 0600，别进 git，
   别贴聊天记录；客户交接后建议改掉初始密码。
7. **证书不是签完就完事**：签在本地、传在面板，中间任何一步没做线上就是过期证书。
8. **重启会中断正在跑的请求**，别在客户高峰期做。

## 10. 日常运维速查

```bash
bin/epanel status                     # SSL/域名/PHP 一览
bin/epanel --json status              # 给脚本用
bin/epanel ssl show                   # 当前证书的 subject/有效期/SAN
bin/epanel domain list
bin/epanel ftp ls /wwwroot
bin/epanel shell                      # 伪 shell：ls/cd/cat/get/put/edit/sql/ssl/php/restart
bin/epanel php version
bin/epanel php set php82
bin/epanel restart
```

内部目录结构：

- `easypanel_cli/` — 内置 CLI 核心源码（MIT，标准库为主）
- `bin/` — `epanel`、`site-sync.py`、`dns-auth.sh`、`dns-cleanup.sh`、`renew-and-deploy.sh`
- `references/links.md` — 主机购买/活动链接与实测边界记录
- `tests/` — 离线解析与工具单元测试
