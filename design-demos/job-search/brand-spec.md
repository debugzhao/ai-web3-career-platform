# 品牌资产

产品本身还没有品牌（线上站标题「AI × Web3 岗位检索」，无 logo、无色彩规范）。三版原型里的产品标识都是临时的，选定方向后再定名字和 logo。

## 公司 logo
`assets/logos/` 下 18 个文件，来自各公司官网的 favicon（Google favicon 服务按域名取，128px；DriveWealth 48px、Krea 64px 为官方最大尺寸）。逐个看过，没有拿错公司。
正式版建议换成 SVG 或高清版本：真实产品里会有上千家公司，需要一个 logo 采集与兜底（首字母头像）方案。

## Favicon
2026-12-09 从 `design-demos/favicons/` 的三个方案里选定 B「行情柱」：深色底上四根柱子，最新一根是信号绿 `#3dd68c`。已接入 `apps/web/app/`，包括 `icon.svg`、`favicon.ico`（16/32/48）和 `apple-icon.png`（180，满版底色，圆角由 iOS 裁）。
