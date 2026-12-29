import { useEffect } from 'react'
import { ChevronRight, FolderPlus, HardDrive, Monitor, Trees } from 'lucide-react'
import { Dialog } from '../../shared/Dialog'
import type { Product } from '../../shared/api'
import { dataFolder, rememberWelcome } from './desktop'
import '../../styles/onboarding.css'

type Props = {
  products: Product[]
  example: (item: Product) => void
  create: () => void
  close: () => void
}

export default function Welcome({ products, example, create, close }: Props) {
  const demo = products.find(item => item.demo && item.name === '松页笔记')
  useEffect(rememberWelcome, [])

  return <Dialog title="欢迎使用 MarketFlow" close={close}>
    <div className="desktop-welcome">
      <p>首次使用默认采用本地模板，无需 API 密钥。你可以先试写文稿、逐篇审核，再模拟发布。系统不会自动发帖。</p>
      <div className="welcome-paths">
        {demo && <button data-focus aria-label="体验松页笔记" onClick={() => example(demo)}>
          <Trees /><span><strong>体验松页笔记</strong>
            <small>打开虚构示例，在「AI 写稿」中选取资料，试写第一份草稿。</small>
          </span><ChevronRight />
        </button>}
        <button data-focus={!demo || undefined} aria-label="新建运营项目" onClick={create}>
          <FolderPlus /><span><strong>新建运营项目</strong>
            <small>选择运营场景，设置受众和平台，再导入自己的 Markdown 资料。</small>
          </span><ChevronRight />
        </button>
      </div>
      <div className="welcome-local">
        <p><HardDrive /><span>项目数据保存在本机 <code>{dataFolder}</code></span></p>
        <p><Monitor /><span>关掉网页后服务仍在运行。要结束服务，请在 Windows 系统托盘右键点击 MarketFlow 图标并选择「安全退出」。</span></p>
      </div>
      <div className="welcome-end">
        <small>随时可从「使用指南」重新打开。</small>
        <button className="button small" onClick={close}>跳过引导</button>
      </div>
    </div>
  </Dialog>
}
