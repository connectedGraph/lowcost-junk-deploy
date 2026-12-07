<p align="center">
  <img src="assets/hero-banner.svg" width="100%" alt="lowcost-junk-deploy — 低成本破烂部署" />
</p>

<p align="center">
  <img src="assets/meme.jpg" width="128" alt="有白饭吃？" /><br/>
  <sub><b>免费 / 几块钱的 EasyPanel 共享主机：</b>没 SSH、禁 <code>exec()</code>、小水管——但白饭都端到嘴边了，总得配双体面筷子。</sub>
</p>

<p align="center">
  <img src="assets/badges/python.svg" alt="Python 3.8+ Stdlib" />
  <img src="assets/badges/skill.svg" alt="Zero Symlinks" />
  <img src="assets/badges/panel.svg" alt="EasyPanel / Kangle" />
  <img src="assets/badges/license.svg" alt="MIT License" />
</p>

<p align="center">
  <a href="#能端什么菜">能端什么菜</a> ·
  <a href="#三步上桌">三步上桌</a> ·
  <a href="#餐具箱与伪-shell">餐具箱</a> ·
  <a href="#去哪找白饭">主机入口</a> ·
  <a href="#破烂主机防翻车指南">防翻车</a> ·
  <a href="#当成-skill-喂给-agent">接入 Skill</a>
</p>

一个把**丐版 EasyPanel / Kangle 虚拟主机**救回现代工作流的纯标准库工具包 + Agent Skill。
不搞软链接，不装庞大依赖，代码全塞在仓库里——再也不用登录十年前的 PHP 面板对着 `<textarea>` 粘 SSL 证书，也不用手工拖 FTP 拖到怀疑人生。

## <img src="assets/icons/compass.svg" width="20" height="20" alt="" /> 能端什么菜

<p align="center">
  <img src="assets/architecture.svg" width="100%" alt="能力边界与协议拓扑" />
</p>

别一听「共享空间」就只敢放静态 HTML——**PHP 5.3–8.3 + PDO + MySQL/SQLite 本身就是完整后端**，官网、博客、低频 JSON API 都能稳稳跑。唯一别干的事，是往这碗 2Mbps 的白饭里硬塞 Redis、WebSocket 或在线 `npm build`。

## <img src="assets/icons/bolt.svg" width="20" height="20" alt="" /> 三步上桌

Python 3.8+ 开箱直接跑 `bin/`，不用 `pip install` 任何前提：

```bash
# 1. 建档案（密码交互输入，或用 EP_PASSWORD 环境变量，0600 存 ~/.config/easypanel-cli/）
bin/epanel config add mysite --url "https://<面板域名>:4412/vhost/index.php" --user "<账号>"

# 2. 绑域名 + 整站 FTP 增量同步（自动跳过 .git / node_modules）
bin/epanel domain add example.com --dir wwwroot/site
bin/site-sync.py ./dist /wwwroot/site --dry-run
bin/site-sync.py ./dist /wwwroot/site

# 3. 传证书 + 开 HTTPS/HTTP2 + 重启生效
bin/epanel ssl upload fullchain.pem privkey.pem
bin/epanel ssl https on && bin/epanel ssl http2 on && bin/epanel restart
```

<details>
<summary>按需展开：代理 fake-IP 绕行、MySQL 建表、DNSPod 一键签/续证书</summary>

- **开了 Clash / mihomo fake-IP？** 如果面板域名被解析成 `198.18.x.x`，FTP/MySQL 会直连失败，建档时补 `--ftp-host <真实IP> --db-host <真实IP>` 即可；没开这类代理不用管。
- **操作 MySQL**：可选装 `pymysql` 后直接跑：
  ```bash
  bin/epanel sql exec "create table if not exists notes (id int primary key auto_increment, body text)"
  ```
- **DNSPod 自动签/续 90 天证书**（需自备 `certbot` + `tccli`）：
  ```bash
  DNS_ZONE=example.com certbot certonly --manual --preferred-challenges dns \
    --manual-auth-hook bin/dns-auth.sh --manual-cleanup-hook bin/dns-cleanup.sh \
    -d app.example.com

  # 到期续期并自动推送到面板 + 校验证书链
  bin/renew-and-deploy.sh app.example.com --zone example.com --profile mysite
  ```

</details>

## <img src="assets/icons/terminal.svg" width="20" height="20" alt="" /> 餐具箱与伪 Shell

| 工具 | 干嘛的 | 依赖 |
| --- | --- | --- |
| [`bin/epanel`](bin/epanel) | 面板控制、SSL、域名、FTP、MySQL、PHP 切换（内置 `easypanel_cli`） | Python 3.8+ 标准库（`sql` 可选 `pymysql`） |
| [`bin/site-sync.py`](bin/site-sync.py) | 整站 FTP 递归增量镜像（支持 `--dry-run` / `--delete`） | Python 3.8+ 标准库 |
| [`bin/dns-auth.sh`](bin/dns-auth.sh) / [`dns-cleanup.sh`](bin/dns-cleanup.sh) | `certbot --manual` 的 DNSPod DNS-01 钩子 | `tccli` + `curl` |
| [`bin/renew-and-deploy.sh`](bin/renew-and-deploy.sh) | 一键续期 + 上传面板 + TLS 复验 | `certbot` + `openssl` |

没有 SSH？用 FTP + MySQL 拼了一个伪 Shell，全命令还支持 `--json` 给 AI 调：

```text
$ bin/epanel shell
epanel:/wwwroot/site> edit config.php    # 拉下来用 $EDITOR 改完自动传回去
epanel:/wwwroot/site> sql show tables
epanel:/wwwroot/site> php php82
epanel:/wwwroot/site> restart
```

> `easypanel_cli/` 源码内嵌自 MIT 项目 [connectedGraph/easypanel-cli](https://github.com/connectedGraph/easypanel-cli)，想全局直接敲 `epanel` 也可在根目录跑 `pip install .`。

## <img src="assets/icons/layers.svg" width="20" height="20" alt="" /> 去哪找白饭

详细渠道与实测笔记在 [references/links.md](references/links.md)，价格与库存随时会变，下单前点开看一眼：

| 渠道 | 直链 | 实测 / 标称参考 |
| --- | --- | --- |
| crzhong `pid=498` | https://cloud.crzhong.cn/cart?action=configureproduct&pid=498 | 实测基准：月流量 `30G` · `2Mbps` · `5` 域名 · MySQL `~50M` · PHP `5.3–8.3` |
| crzhong `pid=507` / `508` | [507](https://cloud.crzhong.cn/cart?action=configureproduct&pid=507) · [508](https://cloud.crzhong.cn/cart?action=configureproduct&pid=508) | 香港 EasyPanel 共享主机活动直链 |
| 嘿华 免费专区 | https://cloud.mhjz1.cn/cart?fid=13&gid=24 | 美/港 EasyPanel 免费版（`0.2 GB` 盘 · `50 MB` 库 · `15M/20M` 共享带宽，经常售罄） |

## <img src="assets/icons/alert.svg" width="20" height="20" alt="" /> 破烂主机防翻车指南

- **面板里的「Shell / 文件管理」是个假终端**：点进去其实是备份还原，别跟它较劲。
- **SSL 是全账号共享一张**：新上传证书会覆盖整个账号下的所有域名；多域名务必签进同一张 SAN，也别把主域泛域名私钥往共享空间塞。
- **切完 PHP 版本记得 `bin/epanel restart`**：不重启进程，网页还是按旧版跑。
- **中文 IDN 域名签不了 ACME**：很多 DNS 服务商不会给 `_acme-challenge.xn--...` 吐 TXT，老实用 ASCII 域名。
- **永远留好「站点 + SQL + DNS」三件套**：便宜主机说跑就跑，能随时打包端走才是真的省钱。

## <img src="assets/icons/cube.svg" width="20" height="20" alt="" /> 当成 Skill 喂给 Agent

整个仓库就是完整自包含的 Skill 目录（内含操作手册 [SKILL.md](SKILL.md)），直接丢进你的 Agent skills 目录即可：

```bash
git clone https://github.com/connectedGraph/lowcost-junk-deploy.git
cp -r lowcost-junk-deploy ~/.claude/skills/lowcost-junk-deploy
python3 -m unittest discover -s tests -v
```

[MIT License](LICENSE)
