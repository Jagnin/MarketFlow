import { useState } from 'react'
import { CheckCircle2, ImagePlus, Images, Palette, X } from 'lucide-react'
import { AssetBrowser } from './AssetBrowser'
import { ImageDetails, ImportImage } from './ImageDialogs'
import { Templates } from './Templates'
import type { Asset } from './api'

export function Assets({ product, open }: { product: number; open: (id: number) => void }) {
  const [brands, showBrands] = useState(false)
  const [dialog, show] = useState<Asset | 'import'>()
  const [categories, update] = useState<string[]>([])
  const [revision, refresh] = useState(0)
  const [batch, reset] = useState(0)
  const [notice, notify] = useState('')

  const close = () => show(undefined)
  function saved(message: string) {
    if (dialog === 'import') reset(n => n + 1)
    else refresh(n => n + 1)
    close()
    notify(message)
  }

  return <div className="content asset-center">
    <div className="page-heading">
      <div><h1>素材中心</h1><p>按产品管理图片和品牌模板，查看稿件引用。</p></div>
      {!brands && <button className="button primary" onClick={() => show('import')}><ImagePlus />导入图片</button>}
    </div>
    <div className="asset-tabs" role="group" aria-label="素材分区">
      <button aria-pressed={!brands} onClick={() => showBrands(false)}><Images />图片素材</button>
      <button aria-pressed={brands} onClick={() => { showBrands(true); notify('') }}><Palette />品牌模板</button>
    </div>
    {brands ? <Templates product={product} /> : <>
      {notice && <div role="status" className="asset-notice"><CheckCircle2 />{notice}
        <button className="icon" aria-label="关闭通知" onClick={() => notify('')}><X /></button>
      </div>}
      <AssetBrowser key={batch} product={product} select={show} revision={revision} categoriesChanged={update} />
      <p className="asset-hint">在稿件审核页点「从素材库选择」即可复用图片。已采用的图片、排版底图与历史版本都会保留。</p>
      {dialog === 'import' ? <ImportImage product={product} categories={categories} close={close} saved={saved} /> :
        dialog && <ImageDetails product={product} categories={categories} close={close} saved={saved} open={open} item={dialog} />}
    </>}
  </div>
}
