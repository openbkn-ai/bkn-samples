# 电商样例与产品镜像

私有仓库 openbkn-ai/ecommerce-admin 的 .github/workflows/build-sample.yml 使用 GitHub Actions、Buildx 和 QEMU 构建并验证 linux/amd64 和 linux/arm64 镜像。工作流使用 ci/sample 下的适配器，手动运行时需提供已审核的 bkn-samples 提交 samples_sha。构建验收使用真实 MariaDB。私有 CI 制品保留 7 天，发布方需另行归档授权分发的版本。

## 镜像发布

在 ecommerce-admin 的 main 分支启用工作流后，手动运行时设置 `publish=true`，通过组织级 SWR_USERNAME 和 SWR_PASSWORD 推送到 `swr.cn-east-3.myhuaweicloud.com/openbkn-ai/ecommerce-admin`。默认标签为 `sha-<完整提交号>`。可额外填写版本号并通过 `mirror_ghcr=true` 同步到 GHCR。每个仓库都从同一份已验收 OCI 制品复制并核对索引及两个架构。发布摘要取自任务摘要中的仓库引用，不能使用 tar 文件校验和。

普通开发分支构建只验证本地临时仓库。开发分支需要上传 SWR 测试镜像时，在触发工作流的提交说明加入 `[publish-swr-test]`，标签格式为 `test-<run_id>-<run_attempt>`。该路径不会写入正式版本或 GHCR。

## 样例发布

在 bkn-samples 根目录执行以下命令，使用新的输出目录。

~~~sh
python -m tools.ecommerce_admin.package_candidate /tmp/sample-candidate
~~~

仅向样例用户交付 out/ecommerce-ops-zh-cn/<版本>/package.tar.gz。样例声明 sample.commerce-admin.v1，使用产品共享的 MariaDB，包中不包含镜像或服务密钥。发布前需确认数据授权。

## 产品发行

发行方从受信的私有 Actions 运行取得 commerce-admin.tar，核对制品校验和后在 bkn-samples 根目录执行以下命令。

~~~sh
python -m tools.ecommerce_admin.package_candidate /tmp/product --product-archive /tmp/commerce-admin.tar
~~~

默认预置 SWR 引用。GHCR 发行包可追加 `--registry ghcr`。工具校验双架构索引、清单及各层摘要，生成 images/commerce-admin.tar 和 images/commerce-admin.ref，供产品发行流程预置。引用按摘要固定。不要将这两个文件放入 Sample，或提交到公开仓库。具体开关见 openbkn-deploy/images/README.md。

电商管理系统通过集群内部 Service 直接提供免 Token 的业务接口。仅在可信样例环境中启用，限制可访问该服务的工作负载，不直接暴露到公网。OpenBKN 自身的登录与授权保持不变。

业务系统与样例共用 bkn-sample-database MariaDB 实例，使用 ecommerce_ops_zh_cn 逻辑库。Chart 在原数据库 Secret 中自动生成并保留 commerce-admin-password。业务容器只读取此键，应用账号仅有本库 SELECT、INSERT、UPDATE、DELETE 权限。若使用 sampleDatabase.existingSecret，须在该 Secret 中预先提供独立的 commerce-admin-password，不能与 mariadb-root-password 相同。卸载样例仅清理本次安装的账号和样例资源，保留共享实例与 Secret。
