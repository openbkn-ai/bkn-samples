# 电商样例与产品镜像

私有仓库 openbkn-ai/ecommerce-admin 的 .github/workflows/build-sample.yml 使用 GitHub Actions、Buildx 和 QEMU 构建并验证 linux/amd64 和 linux/arm64 镜像。工作流使用 ci/sample 下的适配器，独立构建和发布，无需检出样例仓库。构建验收使用真实 MariaDB。私有 CI 制品保留 7 天，发布方需另行归档授权分发的版本。

## 镜像发布

在 ecommerce-admin 的 main 分支启用工作流后，手动运行时设置 `publish=true`，通过组织级 SWR_USERNAME 和 SWR_PASSWORD 推送到 `swr.cn-east-3.myhuaweicloud.com/openbkn-ai/ecommerce-admin`。默认标签为 `sha-<完整提交号>`。可额外填写版本号并通过 `mirror_ghcr=true` 同步到 GHCR。每个仓库都从同一份已验收 OCI 制品复制并核对索引及两个架构。发布摘要取自任务摘要中的仓库引用，不能使用 tar 文件校验和。

仅从 main 手动运行工作流。未启用 publish 时只验证构建产物，不向远端推送镜像。

## 镜像升级与集成验收

发布成功后，将 SWR 多架构索引的 sha256 摘要同时更新到 samples/ecommerce-ops-zh-cn/sample.yaml 的 commerce-admin 服务和 deploy/charts/bkn-commerce-admin/values.yaml 的 image.digest。保留旧摘要即可继续使用上一版。

bkn-samples 的 ecommerce-integration 工作流在相关 PR、主线更新和手动运行时检查这两处引用，运行样例测试，并拉取固定摘要的镜像验证售后协作、过期版本拒绝和事务回滚。通过后上传轻量样例包。运行器需要能读取该 SWR 镜像。

## 样例发布

在 bkn-samples 根目录执行以下命令，使用新的输出目录。

~~~sh
python -m tools.ecommerce_admin.package_candidate /tmp/sample-candidate
~~~

仅向样例用户交付 out/ecommerce-ops-zh-cn/<版本>/package.tar.gz。样例声明 sample.commerce-admin.v1，使用产品共享的 MariaDB，包中不包含镜像或服务密钥。本样例仅使用电商演示数据，不涉及真实业务数据。用户、地址、订单、支付和售后等记录用于模拟业务流程，演示操作不会触发真实支付或退款。

## 产品发行

发行方从受信的私有 Actions 运行取得 commerce-admin.tar，核对制品校验和后在 bkn-samples 根目录执行以下命令。

~~~sh
python -m tools.ecommerce_admin.package_candidate /tmp/product --product-archive /tmp/commerce-admin.tar
~~~

默认预置 SWR 引用。GHCR 发行包可追加 `--registry ghcr`。工具校验双架构索引、清单及各层摘要，生成 images/commerce-admin.tar 和 images/commerce-admin.ref，供产品发行流程预置。引用按摘要固定。不要将这两个文件放入 Sample，或提交到公开仓库。具体开关见 openbkn-deploy/images/README.md。

电商业务容器不单独校验 Token。对外使用电商专属 HTTPS Ingress，通过 Studio 登录 Cookie 和 bkn-safe 校验访问者。登录用户可读写共享演示数据。禁止将免鉴权的内部 Service 直接暴露到公网。若停用默认入口，自定义入口须提供等效访问控制。

业务系统与样例共用 bkn-sample-database MariaDB 实例，使用 ecommerce_ops_cn 逻辑库。Chart 在原数据库 Secret 中自动生成并保留 commerce-admin-password。业务容器只读取此键，应用账号仅有本库 SELECT、INSERT、UPDATE、DELETE 权限。若使用 sampleDatabase.existingSecret，须在该 Secret 中预先提供独立的 commerce-admin-password，不能与 mariadb-root-password 相同。卸载样例仅清理本次安装的账号和样例资源，保留共享实例与 Secret。
