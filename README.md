## 🔌 附录：设备纳管前置配置指南

在将网络设备添加至本系统前，请确保目标设备已开启对应的远程管理服务（Telnet 或 SSH），并配置了具备最高权限（Level 15 或 network-admin）的管理员账号。

以下为 Huawei (eNSP) 和 H3C (HCL) 模拟器环境下的标准初始化配置参考：

### 1. 华为设备 (Huawei VRP) 初始化

#### 开启 Telnet 服务与账号配置
```text
system-view
telnet server enable
user-interface vty 0 4
 authentication-mode aaa
 quit
aaa
 local-user admin password cipher admin@123
 local-user admin privilege level 15(有的路由器填3)
 local-user admin service-type telnet ssh
 quit
```

#### 开启 SSH 服务 (推荐，更安全)
```text
system-view
rsa local-key-pair create
stelnet server enable
user-interface vty 0 4
 authentication-mode aaa
 protocol inbound ssh
 quit
aaa
 local-user admin password cipher admin@123
 local-user admin privilege level 15(有的路由器填3)
 local-user admin service-type ssh telnet
 quit
```

### 2. 华三设备 (H3C Comware) 初始化

#### 开启 Telnet 服务与账号配置
```text
system-view
telnet server enable
line vty 0 4
 authentication-mode scheme
 quit
local-user admin class manage
 password simple admin@123
 authorization-attribute user-role network-admin
 service-type telnet ssh
 quit
```

#### 开启 SSH 服务 (推荐，更安全)
```text
system-view
public-key local create rsa
ssh server enable
line vty 0 4
 authentication-mode scheme
 protocol inbound ssh
 quit
local-user admin class manage
 password simple admin@123
 authorization-attribute user-role network-admin
 service-type ssh telnet
 quit
```

> **⚠️ 注意事项：**
> 1. 以上命令中创建的账号为 `admin`，密码为 `Admin@huawei.123`，请在控制台纳管设备时填入相对应的凭证。
> 2. 为确保系统能够顺利执行 `display current-configuration` 及下发配置，账号必须具备最高管理权限（华为 privilege level 15 或 3，华三 user-role network-admin）。

