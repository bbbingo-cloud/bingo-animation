# 用 FusionCompute 部署这个项目的完整步骤

你可以把 FusionCompute 理解成一个 **云平台/虚拟机管理平台**。

你的目标是：

```text
在 FusionCompute 里面创建一台虚拟机
然后把“冰苟动漫网”项目上传到虚拟机
再在虚拟机里启动前端和后端
最后通过浏览器访问这个网站
```

你的项目本质上是：

```text
前端 Vue：负责网页界面
后端 FastAPI：负责接口和数据库
SQLite 数据库：保存番剧、用户、评论、追番等数据
```

---

# 一、整体部署思路

部署流程可以分成 6 步：

```text
1. 在 FusionCompute 创建虚拟机
2. 启动虚拟机并获取 IP 地址
3. 通过 SSH 连接虚拟机
4. 在虚拟机安装 Python、Node、Docker 等环境
5. 把项目文件上传到虚拟机
6. 在虚拟机运行 start.sh 启动前后端
```

最终访问方式是：

```text
http://虚拟机IP:5173
```

后端接口地址是：

```text
http://虚拟机IP:8000
```

---

# 二、在 FusionCompute 创建虚拟机

## 1. 登录 FusionCompute

你现在已经打开了 FusionCompute 页面。

左侧一般会有：

```text
资源池
虚拟机
模板
存储
网络
```

你截图里当前在：

```text
资源池 -> 虚拟机模板
```

---

## 2. 选择一个虚拟机模板

建议优先选择：

```text
Ubuntu Server 22.04 x64bit
```

原因：

- Python 环境好装
- Node.js 好装
- Docker 好装
- 教程资料多
- 对你的 Vue + FastAPI 项目最友好

如果老师要求国产系统或鲲鹏 ARM，也可以选择：

```text
openEuler
Ubuntu ARM
```

但如果没有硬性要求，建议用 Ubuntu Server。

---

## 3. 点击“按模板部署”

在模板列表右边找到：

```text
按模板部署
```

点击它。

---

## 4. 填写虚拟机信息

建议配置如下：

| 项目       | 建议值                       |
| ---------- | ---------------------------- |
| 虚拟机名称 | `anime-platform`             |
| CPU        | 2 核，推荐 4 核              |
| 内存       | 4GB，推荐 8GB                |
| 磁盘       | 40GB 以上                    |
| 系统       | Ubuntu Server 22.04          |
| 网络       | 选择能和你电脑互通的网络     |
| 登录用户   | root / ubuntu / 模板默认用户 |
| 密码       | 设置一个自己记得住的密码     |

---

## 5. 完成部署并启动虚拟机

部署完成后，进入：

```text
资源池 -> 虚拟机
```

找到刚刚创建的虚拟机：

```text
anime-platform
```

点击：

```text
启动
```

---

# 三、查看虚拟机 IP 地址

启动完成后，点进虚拟机详情页。

找到类似字段：

```text
IP 地址
```

假设看到的是：

```text
192.168.10.25
```

那么后面你的访问地址就是：

```text
http://192.168.10.25:5173
```

后端接口地址就是：

```text
http://192.168.10.25:8000
```

---

# 四、SSH 连接虚拟机

在你 Mac 的终端里输入：

```bash
ssh root@虚拟机IP
```

例如：

```bash
ssh root@192.168.10.25
```

如果模板默认用户是 `ubuntu`，就用：

```bash
ssh ubuntu@192.168.10.25
```

如果是 openEuler，可能是：

```bash
ssh root@192.168.10.25
```

第一次连接会问：

```text
Are you sure you want to continue connecting?
```

输入：

```bash
yes
```

然后输入虚拟机密码。

---

# 五、在虚拟机安装基础环境

你的项目如果直接用 [start.sh](cci:7://file:///Users/bbbingo/Documents/%E5%A4%A7%E4%BA%8C%E4%B8%8B%E5%AD%A6%E6%9C%9F-%E9%B2%B2%E9%B9%8F%E4%BA%91%E6%8A%80%E6%9C%AF%E5%AE%9E%E8%AE%AD%E8%AF%BE/%E9%A1%B9%E7%9B%AE/start.sh:0:0-0:0) 启动，需要这些环境：

```text
Python 3
Node.js
npm
Git
```

如果后面想容器部署，还需要：

```text
Docker
Docker Compose
```

---

# 六、Ubuntu 系统安装命令

如果虚拟机是 Ubuntu，执行：

```bash
sudo apt update
```

安装 Python、Node、npm、Git：

```bash
sudo apt install -y python3 python3-venv python3-pip nodejs npm git curl
```

安装 Docker：

```bash
sudo apt install -y docker.io docker-compose
```

启动 Docker：

```bash
sudo systemctl enable docker
sudo systemctl start docker
```

检查版本：

```bash
python3 --version
node -v
npm -v
docker --version
docker-compose --version
```

---

# 七、openEuler 系统安装命令

如果虚拟机是 openEuler，执行：

```bash
sudo dnf update -y
```

安装基础环境：

```bash
sudo dnf install -y python3 python3-pip nodejs npm git curl
```

安装 Docker：

```bash
sudo dnf install -y docker docker-compose
```

启动 Docker：

```bash
sudo systemctl enable docker
sudo systemctl start docker
```

检查：

```bash
python3 --version
node -v
npm -v
docker --version
```

---

# 八、把项目上传到虚拟机

你的本地项目路径是：

```text
/Users/bbbingo/Documents/大二下学期-鲲鹏云技术实训课/项目
```

推荐上传到虚拟机的：

```text
/opt/anime-platform
```

---

## 方法一：用 scp 上传

在你的 Mac 本地终端执行，不是在虚拟机里执行：

```bash
scp -r "/Users/bbbingo/Documents/大二下学期-鲲鹏云技术实训课/proj.tar" bbbingo@10.42.78.181:/opt/anime-platform
```

例如：

```bash
scp -r "/Users/bbbingo/Documents/大二下学期-鲲鹏云技术实训课/项目" root@192.168.10.25:/opt/anime-platform
```

如果虚拟机用户是 `ubuntu`，可以传到用户目录：

```bash
scp -r "/Users/bbbingo/Documents/大二下学期-鲲鹏云技术实训课/项目" ubuntu@192.168.10.25:/home/ubuntu/anime-platform
```

---

## 方法二：先压缩再上传

本地执行：

```bash
cd "/Users/bbbingo/Documents/大二下学期-鲲鹏云技术实训课"
tar -czf anime-platform.tar.gz 项目
```

上传：

```bash
scp anime-platform.tar.gz root@虚拟机IP:/opt/
```

进入虚拟机后解压：

```bash
cd /opt
tar -xzf anime-platform.tar.gz
mv 项目 anime-platform
```

---

# 九、进入项目目录

SSH 登录虚拟机后执行：

```bash
cd /opt/anime-platform
```

如果你传到了 ubuntu 用户目录：

```bash
cd /home/ubuntu/anime-platform
```

查看目录：

```bash
ls
```

应该能看到：

```text
backend
frontend
docker-compose.yml
start.sh
stop.sh
README.md
```

---

# 十、给脚本执行权限

如果上传后权限丢失，执行：

```bash
chmod +x start.sh stop.sh
```

---

# 十一、直接启动项目

你现在已经有一键启动脚本，所以最简单方式是：

```bash
./start.sh
```

启动成功后会显示：

```text
前端地址：http://localhost:5173
后端地址：http://localhost:8000
```

注意：

在虚拟机里面显示 `localhost`，但你在自己电脑浏览器访问时，要换成虚拟机 IP。

例如虚拟机 IP 是：

```text
192.168.10.25
```

那么你电脑浏览器打开：

```text
http://192.168.10.25:5173
```

后端接口：

```text
http://192.168.10.25:8000/api/animes
```

---

# 十二、停止项目

在虚拟机项目目录执行：

```bash
./stop.sh
```

这个脚本会停止：

```text
前端 5173
后端 8000
```

---

# 十三、查看日志

项目启动后，如果网页打不开，可以查看日志。

## 后端日志

```bash
cat logs/backend.log
```

实时查看：

```bash
tail -f logs/backend.log
```

## 前端日志

```bash
cat logs/frontend.log
```

实时查看：

```bash
tail -f logs/frontend.log
```

---

# 十四、如果浏览器访问不了

按下面顺序检查。

---

## 1. 检查服务有没有启动

在虚拟机里执行：

```bash
lsof -i:5173
lsof -i:8000
```

或者：

```bash
ss -lntp | grep -E "5173|8000"
```

如果看到：

```text
0.0.0.0:5173
0.0.0.0:8000
```

说明服务启动了。

---

## 2. 检查防火墙

Ubuntu：

```bash
sudo ufw allow 5173
sudo ufw allow 8000
sudo ufw reload
```

如果 `ufw` 没开启，可以忽略。

openEuler / CentOS：

```bash
sudo firewall-cmd --add-port=5173/tcp --permanent
sudo firewall-cmd --add-port=8000/tcp --permanent
sudo firewall-cmd --reload
```

---

## 3. 检查 FusionCompute 网络

需要确认：

- 虚拟机有 IP
- 你的电脑和虚拟机在同一个网络或可路由
- 虚拟机安全组/防火墙没有禁止访问
- FusionCompute 虚拟交换机配置正常

可以在你 Mac 本地测试：

```bash
ping 虚拟机IP
```

例如：

```bash
ping 192.168.10.25
```

如果 ping 不通，说明网络还没通，不是项目问题。

---

# 十五、推荐正式部署方式：Docker 部署

上面 [./start.sh](cci:7://file:///Users/bbbingo/Documents/%E5%A4%A7%E4%BA%8C%E4%B8%8B%E5%AD%A6%E6%9C%9F-%E9%B2%B2%E9%B9%8F%E4%BA%91%E6%8A%80%E6%9C%AF%E5%AE%9E%E8%AE%AD%E8%AF%BE/%E9%A1%B9%E7%9B%AE/start.sh:0:0-0:0) 更适合开发和演示。

如果你要符合实训里“容器化部署”的要求，建议使用 Docker 部署。

你的项目根目录已经有：

```text
docker-compose.yml
```

可以直接试：

```bash
docker-compose up -d --build
```

或者新版 Docker：

```bash
docker compose up -d --build
```

启动后查看：

```bash
docker ps
```

应该看到：

```text
anime-backend
anime-frontend
```

---

# 十六、Docker 部署访问地址

你的 [docker-compose.yml](cci:7://file:///Users/bbbingo/Documents/%E5%A4%A7%E4%BA%8C%E4%B8%8B%E5%AD%A6%E6%9C%9F-%E9%B2%B2%E9%B9%8F%E4%BA%91%E6%8A%80%E6%9C%AF%E5%AE%9E%E8%AE%AD%E8%AF%BE/%E9%A1%B9%E7%9B%AE/docker-compose.yml:0:0-0:0) 当前配置是：

```yaml
ports:
  - "8000:8000"
```

后端：

```text
http://虚拟机IP:8000
```

前端配置是：

```yaml
ports:
  - "8080:80"
```

所以 Docker 部署时，前端访问：

```text
http://虚拟机IP:8080
```

不是 5173。

也就是说：

| 部署方式            | 前端地址               | 后端地址               |
| ------------------- | ---------------------- | ---------------------- |
| start.sh 开发启动   | `http://虚拟机IP:5173` | `http://虚拟机IP:8000` |
| Docker Compose 部署 | `http://虚拟机IP:8080` | `http://虚拟机IP:8000` |

---

# 十七、Docker 常用命令

## 启动

```bash
docker-compose up -d --build
```

## 停止

```bash
docker-compose down
```

## 查看容器

```bash
docker ps
```

## 查看后端日志

```bash
docker logs -f anime-backend
```

## 查看前端日志

```bash
docker logs -f anime-frontend
```

## 重启

```bash
docker-compose restart
```

---

# 十八、建议你答辩时采用 Docker 方式

因为实训要求里面明确有：

```text
容器环境搭建
容器化部署
容器运行日志
自动化部署
```

所以答辩时最好这样说：

```text
开发调试阶段使用 start.sh 一键启动前后端；
正式部署阶段使用 Docker Compose 一键构建并启动前端、后端容器。
```

---

# 十九、部署后的功能演示顺序

部署成功后，你可以按这个顺序演示：

## 1. 首页发现大厅

访问：

```text
http://虚拟机IP:5173
```

或 Docker 部署：

```text
http://虚拟机IP:8080
```

演示：

- 番剧列表
- 搜索
- 标签筛选
- 年份筛选
- 评分筛选
- 状态筛选

---

## 2. 用户登录

演示：

- 注册
- 登录
- 用户中心
- 修改头像
- 修改昵称
- 修改密码
- 修改兴趣标签

---

## 3. 推荐功能

演示：

- 猜你喜欢
- 点击“换一批”
- 发现大厅“换一批”

---

## 4. 番剧详情页

演示：

- 番剧封面
- 简介
- 制作公司
- 声优
- 播放源跳转
- 短评
- 相似拓展
- 相似拓展换一批

---

## 5. 追番与评论

演示：

- 更新追番
- 提交评分
- 提交评论
- 查看评论记录

---

## 6. 后台管理

管理员登录后演示：

- 管理控制台
- 查看统计指标
- 新增番剧
- 删除番剧
- Bangumi 数据导入

---

## 7. 内容安全

演示：

```text
情色
涉政
```

这些词在页面会显示为：

```text
**
**
```

说明系统实现了敏感词过滤。

---

# 二十、数据库备份

你的数据库是：

```text
backend/anime.db
```

备份命令：

```bash
mkdir -p backups
cp backend/anime.db backups/anime-$(date +%Y%m%d-%H%M%S).db
```

查看备份：

```bash
ls backups
```

恢复数据库：

```bash
cp backups/某个备份.db backend/anime.db
./stop.sh
./start.sh
```

Docker 部署恢复：

```bash
cp backups/某个备份.db backend/anime.db
docker-compose restart backend
```

---

# 二十一、FusionCompute 快照

在这些节点建议做快照：

- **虚拟机创建完成**
- **Docker 安装完成**
- **项目上传完成**
- **项目部署成功**
- **答辩前最终版本**

FusionCompute 里面一般路径是：

```text
虚拟机 -> 更多 -> 快照 -> 创建快照
```

快照名称建议：

```text
anime-platform-init
anime-platform-docker-ready
anime-platform-deployed
anime-platform-final
```

这样出问题可以直接回滚。

---

# 二十二、最终你应该执行的命令总结

假设虚拟机是 Ubuntu。

## 1. 安装环境

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nodejs npm git curl docker.io docker-compose
sudo systemctl enable docker
sudo systemctl start docker
```

## 2. 上传项目

本地 Mac 执行：

```bash
scp -r "/Users/bbbingo/Documents/大二下学期-鲲鹏云技术实训课/项目" root@虚拟机IP:/opt/anime-platform
```

## 3. 登录虚拟机

```bash
ssh root@虚拟机IP
```

## 4. 进入项目

```bash
cd /opt/anime-platform
chmod +x start.sh stop.sh
```

## 5. 开发方式启动

```bash
./start.sh
```

访问：

```text
http://虚拟机IP:5173
```

停止：

```bash
./stop.sh
```

## 6. Docker 方式启动

```bash
docker-compose up -d --build
```

访问：

```text
http://虚拟机IP:8080
```

停止：

```bash
docker-compose down
```

---

# 二十三、最通俗解释

你可以这样理解：

```text
FusionCompute 是机房里的云电脑管理平台。
我们先在里面创建一台 Linux 云电脑。
然后把冰苟动漫网项目复制到这台云电脑上。
接着在云电脑里安装运行环境。
最后启动前端和后端。
前端负责网页，后端负责数据。
用户通过浏览器访问虚拟机 IP，就能打开网站。
```

# 推荐你最终采用的方案

如果只是演示功能：

```bash
./start.sh
```

如果是答辩、验收、体现容器化：

```bash
docker-compose up -d --build
```

**建议答辩时重点展示 Docker Compose 部署，因为更符合 FusionCompute + 容器部署的实训要求。**