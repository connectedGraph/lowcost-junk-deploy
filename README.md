<p align="center">
  <img src="assets/hero-banner.svg" width="100%" alt="lowcost-junk-deploy — 低成本破烂部署" />
</p>

<p align="center">
  <img src="assets/meme.jpg" width="150" alt="有白饭吃？" />
</p>

<p align="center">
  <img src="assets/badges/python.svg" alt="Python 3.8+ Stdlib" />
  <img src="assets/badges/skill.svg" alt="Zero Symlinks" />
  <img src="assets/badges/panel.svg" alt="EasyPanel / Kangle" />
  <img src="assets/badges/license.svg" alt="MIT License" />
</p>

<p align="center">
  <a href="#适用边界与协议架构">边界与架构</a> ·
  <a href="#快速上手">快速上手</a> ·
  <a href="#内建工具与伪-shell">内建工具</a> ·
  <a href="#ssl-证书与安全底线">证书与安全</a> ·
  <a href="#实测主机与交付清单">主机与交付</a> ·
  <a href="#真实踩坑录">踩坑录</a> ·
  <a href="#目录结构与接入为-skill">接入 Skill</a>
</p>

---

几块钱一年、甚至免费领的 EasyPanel / Kangle 共享虚拟主机，平时拿来挂小站点、给预算吃紧的项目做接口其实很能打。真正劝退人的往往不是性能，而是**操作体验停留在十年前**：没有 SSH、没有官方 API、每次换 SSL 证书要登录老旧 PHP 面板往 `<textarea>` 里手动粘贴、传站点只能靠笨重的 FTP 客户端。

**lowcost-junk-deploy** 把这套「廉价共享主机上线流程」直接做成了开箱即用的 **Agent Skill + 纯标准库工具集**。核心 CLI 源码直接内嵌在仓库里，不搞软链接，不依赖外部环境，clone 下来就能让 AI Agent 或你自己一条龙走完**建档、绑域名、增量传站、建 MySQL 表、签传 SSL、打包交付**。

---

## <img src="assets/icons/compass.svg" width="20" height="20" alt="" /> 适用边界与协议架构

<p align="center">
  <img src="assets/architecture.svg" width="100%" alt="能力边界与协议拓扑图" />
</p>

很多人一听「共享虚拟主机」就以为只能放静态 HTML，其实 **PHP 5.3–8.3 + PDO + MySQL / SQLite 本身就是完整的动态后端**，写登录鉴权、JSON API、表单后台或挂 Typecho / WordPress 都没问题。

它真正的硬边界只有三条：**无 SSH**、**PHP `exec` 被禁用**、**小水管带宽**（典型活动机 2Mbps / 30G 月流量）。因此它适合轻量站点和低频 CRUD，明确不适合常驻 Worker、WebSocket、需要调用系统二进制（如 `ffmpeg`）的服务，也绝不能把唯一数据副本留在上面。

---

## <img src="assets/icons/bolt.svg" width="20" height="20" alt="" /> 快速上手

<p align="center">
  <img src="assets/workflow.svg" width="100%" alt="5 步上线交付流水线" />
</p>

整个仓库基于 Python 3.8+ 标准库，不需要提前 `pip install` 任何东西，直接在仓库根目录运行 `bin/` 下的脚本即可。

### 1. 添加面板连接档案

```bash
bin/epanel config add mysite \
  --url "https://<面板域名>:4412/vhost/index.php" \
  --user "<面板账号>"
bin/epanel config use mysite
bin/epanel status
```

密码支持交互输入或环境变量 `EP_PASSWORD`，档案以 `0600` 权限保存在 `~/.config/easypanel-cli/config.json`。

> **关于代理环境下的 `--ftp-host` / `--db-host`**：默认情况下 FTP 和 MySQL 会直接复用 `--url` 里的主机名。只有当你本机开启了透明代理 / TUN 的 **fake-IP 模式**（比如 Clash / mihomo 把面板域名劫持解析成了 `198.18.x.x` 保留地址），FTP 和 MySQL 直连才会超时或被拒；此时追加 `--ftp-host <服务器真实IP> --db-host <服务器真实IP>` 绕过域名解析即可。无此类代理可忽略。

### 2. 绑定域名并增量同步站点

```bash
# 绑定域名到指定子目录（需先在 DNS 侧加 A 记录指向主机 IP）
bin/epanel domain add example.com --dir wwwroot/site
curl -sI http://example.com | head -1

# 整站递归 FTP 镜像同步（按 size + mtime 仅传变更文件，自动跳过 .git / node_modules）
bin/site-sync.py ./dist /wwwroot/site --dry-run
bin/site-sync.py ./dist /wwwroot/site
```

需要跑后端数据库时，可通过 `bin/epanel sql` 直接建表或查库（该子命令需可选安装 `pymysql`）：

```bash
bin/epanel sql exec "create table if not exists notes (id int primary key auto_increment, body text)"
```

### 3. 签发并推送 SSL 证书

```bash
# 使用内置 DNSPod DNS-01 钩子签证书（其他 DNS 厂商可用 acme.sh 替代）
DNS_ZONE=example.com certbot certonly --manual --preferred-challenges dns \
  --manual-auth-hook   bin/dns-auth.sh \
  --manual-cleanup-hook bin/dns-cleanup.sh \
  -d app.example.com

# 一键上传 fullchain + 私钥并开启强制 HTTPS / HTTP2
bin/epanel ssl upload /etc/letsencrypt/live/app.example.com/fullchain.pem \
                      /etc/letsencrypt/live/app.example.com/privkey.pem
bin/epanel ssl https on
bin/epanel ssl http2 on
bin/epanel restart
```

---

## <img src="assets/icons/terminal.svg" width="20" height="20" alt="" /> 内建工具与伪 Shell

| 工具 | 用途 | 运行依赖 |
| --- | --- | --- |
| [`bin/epanel`](bin/epanel) | 面板控制、SSL、域名、FTP、MySQL、PHP 版本切换与伪 Shell | Python 3.8+ 标准库（`sql` 可选 `pymysql`） |
| [`bin/site-sync.py`](bin/site-sync.py) | 整站 FTP 递归增量同步（`--dry-run` / `--size-only` / `--delete`） | Python 3.8+ 标准库 |
| [`bin/dns-auth.sh`](bin/dns-auth.sh) / [`bin/dns-cleanup.sh`](bin/dns-cleanup.sh) | `certbot --manual` 用的 DNSPod DNS-01 自动解析写/删钩子 | `tccli` + `curl` |
| [`bin/renew-and-deploy.sh`](bin/renew-and-deploy.sh) | 到期续期并自动调用 `bin/epanel` 上传、重启与 TLS 复验 | `certbot` + `openssl` |

> `easypanel_cli/` 源码直接内嵌自 MIT 开源项目 [connectedGraph/easypanel-cli](https://github.com/connectedGraph/easypanel-cli)。如果不想每次带 `bin/` 前缀，也可以在根目录可选执行 `pip install .` 把 `epanel` 注册到全局 `PATH`。

没有 SSH 时，`bin/epanel shell` 提供了一个基于 FTP + MySQL + 面板接口的交互式伪 Shell，覆盖绝大多数远程运维操作：

```text
$ bin/epanel shell
epanel:/> cd /wwwroot/site
epanel:/wwwroot/site> ls
epanel:/wwwroot/site> edit config.php        # 自动拉取到 $EDITOR，保存后回传
epanel:/wwwroot/site> sql show tables
epanel:/wwwroot/site> php php82
epanel:/wwwroot/site> restart
```

所有 `bin/epanel` 命令均支持 `--json` 输出，方便直接编排进自动化流程或 AI Agent 调用链。

---

## <img src="assets/icons/shield.svg" width="20" height="20" alt="" /> SSL 证书与安全底线

- **账号级 SSL 机制**：EasyPanel 的证书不是按域名隔离，而是**整个面板账号共用一张证书**。如果一个账号绑了多个域名，签证书时务必把所有域名都写进 SAN 列表，否则新证书会覆盖掉原有域名导致证书不匹配。
- **别把泛域名私钥丢进共享主机**：共享主机本质是多租户环境，建议只为当前站点的子域签单域证书，避免主域通配符私钥横向泄露。
- **90 天自动续期与回传**：Let's Encrypt 续期只更新本地文件，不会自动进面板。可定期跑内置脚本一次完成续期、上传与在线校验证书有效期：
  ```bash
  bin/renew-and-deploy.sh app.example.com --zone example.com --profile mysite
  ```
- **PHP 安全习惯**：SQL 一律走 PDO Prepared Statement，密码用 `password_hash()`，上传目录通过 `.htaccess` 或面板规则禁掉 PHP 解析，生产环境关闭错误堆栈输出。

---

## <img src="assets/icons/layers.svg" width="20" height="20" alt="" /> 实测主机与交付清单

以 **crzhong（铬中智擎）香港 EasyPanel 共享主机** 为基准实测环境，更多渠道入口及实时注意事项见 [references/links.md](references/links.md)。

| 渠道 / 入口 | 直链 | 参考规格（价格与库存以页面为准） |
| --- | --- | --- |
| crzhong `pid=498` | https://cloud.crzhong.cn/cart?action=configureproduct&pid=498 | 基准实测：月流量 `30G` · `2Mbps` · `5` 域名 · MySQL `~50M` · PHP `5.3–8.3` |
| crzhong `pid=507` | https://cloud.crzhong.cn/cart?action=configureproduct&pid=507 | 活动配置直链（香港 EasyPanel 共享主机） |
| crzhong `pid=508` | https://cloud.crzhong.cn/cart?action=configureproduct&pid=508 | 活动配置直链（香港 EasyPanel 共享主机） |
| 嘿华 免费专区 | https://cloud.mhjz1.cn/cart?fid=13&gid=24 | 美国/香港 EasyPanel 免费版（`0.2 GB` 盘 · `50 MB` 库 · `15M/20M` 共享带宽） |

给客户交差前，把下面几件事确认掉能省掉九成扯皮：

- **可搬迁三件套**：本地或客户自有存储里必须保留一份「站点目录打包 + SQL 导出 + DNS 记录」，便宜主机说停就停，能整体端走才算稳。
- **一人一户一库**：一个客户独立开一个面板账号，别把多个客户塞进同一账号互相影响配额和证书。
- **写明续期与网络预期**：交代清楚证书 90 天续期归谁管、香港节点免备案但大陆直连晚高峰存在延迟波动。

---

## <img src="assets/icons/alert.svg" width="20" height="20" alt="" /> 真实踩坑录

1. **中文 IDN 域名签不了 ACME**：部分 DNS 服务商（含 DNSPod）不会为 `_acme-challenge.xn--...` 正确发布权威 TXT，Let's Encrypt 会报 `No TXT record found`；建议直接用 ASCII 域名签证书。
2. **切完 PHP 版本要手动重启**：只切面板下拉框不会立即生效，需要补一次 `bin/epanel restart`。
3. **面板里的「Shell / 文件管理」不是终端**：EasyPanel 该页面实际上是备份/还原入口，别在上面找命令行。
4. **面板无 CSRF、无 API Token**：登录仅靠表单 Cookie，账号密码等于全部控制权。本地配置保持 `0600`，不要写进仓库或截图。
5. **重启会打断正在执行的 PHP 请求**：尽量避开业务访问高峰操作。

---

## <img src="assets/icons/cube.svg" width="20" height="20" alt="" /> 目录结构与接入为 Skill

```text
lowcost-junk-deploy/
├── SKILL.md                  # Agent Skill 核心操作手册（全相对路径）
├── README.md                 # 本说明文档
├── LICENSE                   # MIT License
├── pyproject.toml            # 可选：pip install . 注册全局 epanel
├── easypanel_cli/            # 内嵌 CLI 核心包（Python 3.8+ 标准库）
├── bin/
│   ├── epanel                # 独立 CLI 入口（无需安装即可执行）
│   ├── site-sync.py          # FTP 递归增量镜像同步
│   ├── dns-auth.sh           # DNSPod DNS-01 auth hook
│   ├── dns-cleanup.sh        # DNSPod DNS-01 cleanup hook
│   └── renew-and-deploy.sh   # 续期 + 上传 + TLS 校验脚本
├── references/
│   └── links.md              # 活动主机入口与配额实测清单
├── tests/                    # 离线单元测试
└── assets/                   # 图标、SVG 图解与顶部配图
```

本仓库本身就是自包含的完整 Skill 目录，按你习惯的方式放进对应 Agent 的 skills 目录即可：

```bash
git clone https://github.com/connectedGraph/lowcost-junk-deploy.git
cp -r lowcost-junk-deploy ~/.claude/skills/lowcost-junk-deploy
```

跑一遍离线单测确认环境正常：

```bash
python3 -m unittest discover -s tests -v
```

---

## License

[MIT](LICENSE)
