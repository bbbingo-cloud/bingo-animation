# FusionCompute 安全组导致服务不可访问 · 排查记录

> 记录日期：2026-05-26  
> 环境：FusionCompute 虚拟机（Ubuntu，IP: 10.42.78.235）

---

## 一、问题现象

| 现象 | 错误信息 |
|------|----------|
| 浏览器访问 `http://10.42.78.235:8080` | `ERR_CONNECTION_REFUSED` |
| 等待一段时间后再访问 | `ERR_CONNECTION_TIMED_OUT` |
| 服务器内部 curl 测试 | ✅ 正常返回 200 |
| Mac curl 测试同一地址 | ❌ 立即失败，exit code 7 |

---

## 二、排查过程

### 第一阶段：误判为服务问题

最初认为是后端服务本身的问题，进行了以下操作：
- 检查 systemd 服务状态 → `active`
- 检查端口监听 → `ss -tlnp` 显示正常监听在 `0.0.0.0:8080`
- 内部 curl 测试 → 正常返回前端 HTML

**结论**：服务本身完全正常，问题不在服务层面。

### 第二阶段：误判为 iptables 问题

检查防火墙规则：
```bash
iptables -L INPUT -n --line-numbers
```

输出显示：
- `Chain INPUT (policy ACCEPT)` — 默认策略为全放行
- 大量 `ACCEPT` 规则，端口 8080 已明确放行
- 无任何 `REJECT` 或 `DROP` 规则

**结论**：iptables 正常，问题不在 VM 内部防火墙。

### 第三阶段：误判为 nginx 冲突

发现 `anime-nginx.service` 在抢占 8080 端口导致 uvicorn 无法绑定：
```
anime-nginx.service    loaded  active  running  Anime nginx (port 80 hold)
anime-backend.service  loaded  activating  auto-restart
```

修复：停用 `anime-nginx.service` 后 uvicorn 成功绑定 8080。  
但外部依然无法访问。

### 第四阶段：确认为网络层问题

关键测试对比：

| 测试 | 结果 |
|------|------|
| `curl http://127.0.0.1:8080` | ✅ 200 OK |
| `curl http://10.42.78.235:8080`（从 Mac） | ❌ timeout |
| `nc 10.42.78.235 22`（SSH，从 Mac） | ❌ Connection refused |
| `nc 10.42.78.235 8080`（有监听，从 Mac） | ❌ timeout |

分析：
- 无监听的端口（22）收到立即 RST → Mac 数据包能到达 VM
- 有监听的端口（8080）超时 → VM 的 SYN-ACK 被外层拦截
- **定位**：FusionCompute 虚拟网络层在 VM 外部拦截了所有入站新连接

### 第五阶段：找到根本原因

**用户发现 FusionCompute 安全组将入站流量全部封锁。**

---

## 三、根本原因

**FusionCompute 安全组（Security Group）默认拒绝所有入站（Ingress）流量。**

```
互联网/校园网
     ↓
FusionCompute 虚拟交换机
     ↓ 安全组规则：DENY 所有入站  ← 问题所在
     ↓
VM: 10.42.78.235
     ↓
uvicorn:8080（正常运行）
```

FusionCompute 的安全组在 VM 的网络接口外层工作，iptables、服务配置等 VM 内部的操作完全无法影响它。

---

## 四、解决方法

### 操作步骤
1. 登录 FusionCompute 管理界面：`https://10.42.78.30:8443`
2. 进入目标虚拟机的网络配置
3. 找到绑定的安全组（Security Group）
4. 删除或修改入站限制规则，允许所需端口的入站流量
5. 或直接解绑/删除安全组

### 验证
```bash
# 从外部测试（Mac 或其他设备）
curl http://10.42.78.235:8080/api/animes?limit=1
# 返回 JSON 数据即为成功
```

---

## 五、连带发现并修复的问题

排查过程中发现并修复了以下额外问题：

### 5.1 `anime-nginx.service` 抢占端口
- **现象**：uvicorn 一直处于 `activating (auto-restart)` 状态
- **原因**：旧的 `anime-nginx.service` 监听在 8080，导致 uvicorn 无法绑定
- **修复**：`systemctl stop anime-nginx && systemctl disable anime-nginx`

### 5.2 systemd 重启策略不当
- **原因**：`Restart=on-failure` 对收到 SIGTERM（正常退出码 0）不会重启
- **修复**：改为 `Restart=always` + `StartLimitIntervalSec=0`

### 5.3 iptables NAT 规则污染
- **原因**：多次执行脚本留下了 NAT PREROUTING 规则和 conntrack 状态
- **修复**：`iptables -t nat -F` 清空 NAT 表

---

## 六、经验教训

1. **先排查网络层**：遇到外部访问不通但内部正常时，优先检查防火墙/安全组，而不是服务配置
2. **FusionCompute 安全组优先级最高**：它在 VM 之外，VM 内部的 iptables 对它无效
3. **ERR_CONNECTION_REFUSED vs TIMED_OUT 区别**：
   - `REFUSED`：VM 内核发送 RST（无监听），或安全组 REJECT
   - `TIMED_OUT`：安全组 DROP（丢包），或有监听但 SYN-ACK 被拦截
4. **安全组应开放必要端口**：至少开放 8080（或应用端口）的入站 TCP 流量

---

## 七、最终服务配置

```ini
# /etc/systemd/system/anime-backend.service
[Unit]
Description=Anime Platform Backend
After=network.target
StartLimitIntervalSec=0

[Service]
Type=simple
User=bbbingo
WorkingDirectory=/opt/anime-platform/backend
ExecStart=/opt/anime-platform/backend/.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8080
Restart=always
RestartSec=3
StartLimitIntervalSec=0

[Install]
WantedBy=multi-user.target
```

访问地址：`http://10.42.78.235:8080`
