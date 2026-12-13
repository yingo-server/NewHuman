# UI 组件与设计约定

本目录是管理台的轻量组件层，不引入重型 UI 库，全部基于原生 HTML + Tailwind 4 + `clsx`。

## 组件

| 组件 | 文件 | 用途 |
|---|---|---|
| `Button` | `Button.tsx` | 按钮；`variant` = primary/secondary/ghost/danger，`size` = sm/md，`loading` 显示旋转指示并禁用，`icon` 放前置图标。 |
| `Input` / `Select` / `Textarea` / `FormError` | `Field.tsx` | 带 label、hint、错误态（`aria-invalid` + `aria-describedby`）的表单控件，自动 `useId`。 |
| `Card` / `CardHeader` / `CardBody` | `Card.tsx` | 内容分区容器。 |
| `Table` / `TableSkeleton` / `EmptyState` / `ErrorState` | `Table.tsx` | 列表渲染；宽屏表格、窄屏（< md）自动转卡片；配套骨架、空状态、错误重试。 |
| `Dialog` / `ConfirmDialog` | `Dialog.tsx` | Portal 模态框，焦点陷阱、Esc 关闭、焦点恢复、`aria-modal`；删除确认封装。 |
| `Badge` / `StatusBadge` | `Badge.tsx` | 状态/类型标签；`StatusBadge` 根据 status 推断语义色。 |

## 设计令牌

定义于 `src/app/styles.css` 的 Tailwind `@theme`，使用时即普通 Tailwind 类：

- 表面：`bg-bg` → `bg-surface-0/1/2/3`，描边 `border-line` / `border-line-strong`
- 文本：`text-fg` / `text-muted` / `text-faint`
- 单一强调色：`accent`（冷青），hover/press/fg 三个变体
- 语义色：`success` / `warning` / `danger`
- 阴影：`shadow-panel` / `shadow-panel-lg`

约定：字号与间距只用 Tailwind scale；圆角统一 `rounded-lg`（容器 `rounded-xl`，小标签 `rounded-md`）；焦点态一律 `focus-visible:ring-2 focus-visible:ring-accent`；等宽内容用 `font-mono`（ID、URL、数字）。

## 状态与数据

- 服务端状态全部由 TanStack Query 管理；`core/store.ts` 的 zustand 仅保存登录 token（localStorage 持久化）。
- 所有列表页必须实现 loading（骨架 + 控件禁用）、empty、error（可重试）三态。
- 表单有 label、必填/格式校验、提交中禁用态；删除必须经 `ConfirmDialog`。
- 401 由 `core/api.ts` 统一清 token 并回到登录；错误体 problem+json 解析为 `ApiError`。
- 窄屏表格转卡片，侧栏收起为抽屉；键盘可达，所有交互元素有可访问名称。
