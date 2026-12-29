import { palettes, type Design, type Variant } from './brand'
import { textBox } from './brandText'

type Context = CanvasRenderingContext2D
const number = (n: number) => String(n).padStart(2, '0')

export function designBands(variant: Variant, wide: boolean): [number, number] {
  switch (variant) {
    case 'cover': return wide ? [26, 17] : [22, 15]
    case 'step': return wide ? [26, 17] : [21, 16]
    case 'knowledge': return wide ? [33, 16] : [31, 15]
    case 'summary': return wide ? [11, 31] : [9, 25]
  }
}

function rect(ctx: Context, color: string, x: number, y: number, width: number, height: number) {
  ctx.fillStyle = color
  ctx.fillRect(x, y, width, height)
}

// Two overlapping sheets form the series mark.
function mark(ctx: Context, x: number, y: number, size: number, ink: string, accent: string) {
  ctx.save()
  ctx.translate(x, y)
  ctx.scale(size, size)
  ctx.beginPath()
  ctx.moveTo(0, -.35)
  ctx.lineTo(.41, -.48)
  ctx.lineTo(.41, .34)
  ctx.lineTo(0, .46)
  ctx.fillStyle = ink
  ctx.fill()
  ctx.beginPath()
  ctx.moveTo(.51, -.25)
  ctx.lineTo(.94, -.38)
  ctx.lineTo(.94, .17)
  ctx.quadraticCurveTo(.94, .38, .51, .44)
  ctx.fillStyle = accent
  ctx.fill()
  ctx.restore()
}

function masthead(ctx: Context, design: Design, margin: number, height: number, dark: boolean) {
  const { brand, index, total } = design
  const { ink, accent, paper } = palettes[brand.palette]
  const color = dark ? paper : ink
  const w = ctx.canvas.width, icon = Math.min(height * .52, w * .05)
  const cy = height * .55
  let start = margin
  if (brand.name) {
    mark(ctx, margin, cy, icon, color, accent)
    start += icon * 1.35
    start += textBox(ctx, brand.name, { x: start, y: cy - icon / 2, w: w * .56, h: icon }, {
      size: icon * .79, ink: color, family: brand.font, nowrap: true,
    }) + icon * .67
  }
  const end = w - margin
  const right = end - textBox(ctx, number(index + 1) + ' / ' + number(total),
    { x: end - w * .17, y: cy - icon / 2, w: w * .17, h: icon },
    { size: icon * .68, ink: color, family: 'sans', align: 'right', nowrap: true })
  const length = right - start - icon * .67
  const line = Math.max(1, Math.round(icon * .055))
  rect(ctx, color + '42', start, Math.round(cy), length, line)
  rect(ctx, accent, start, Math.round(cy), length * (index + 1) / total, line)
}

function points(ctx: Context, design: Design, y: number, height: number, margin: number) {
  const { brand, points } = design
  const { paper, ink, tint, accent } = palettes[brand.palette]
  const w = ctx.canvas.width
  const cell = (w - margin * 2) / points.length
  const icon = Math.min(height * .5, cell * .21)
  points.forEach((point, i) => {
    const x = margin + i * cell
    const bg = i % 2 ? tint : ink
    const color = i % 2 ? ink : paper
    rect(ctx, bg, x, y, cell + .5, height)
    const radius = icon * .45, cx = x + icon, cy = y + height * .5
    ctx.beginPath()
    ctx.arc(cx, cy, radius, 0, Math.PI * 2)
    ctx.fillStyle = color
    ctx.fill()
    textBox(ctx, String(i + 1), { x: cx - radius, y: cy - radius, w: 2 * radius, h: 2 * radius },
      { size: icon * .58, family: 'sans', ink: bg, align: 'center' })
    const left = icon * 1.78
    textBox(ctx, point, { x: x + left, y: y + height * .08, w: cell - left - icon * .35, h: height * .84 },
      { size: Math.min(height * .45, w * .041), family: brand.font, ink: color })
  })
  rect(ctx, accent, margin, y, Math.max(2, w * .005), height)
}

// Never redraw the text with the image model. Work from the immutable
// source at its native size so each revision can be typeset independently.
export function paintDesign(ctx: Context, image: ImageBitmap, heading: string, caption: string, design: Design) {
  const { brand, variant } = design
  const { ink, paper, accent, tint } = palettes[brand.palette]
  const family = brand.font
  const w = image.width, h = image.height, wide = w > h
  const [upper, lower] = designBands(variant, wide)
  const top = Math.round(h * upper / 100), bottom = Math.round(h * lower / 100)
  const mast = variant === 'summary' ? top : Math.round(h * (wide ? .092 : .071))
  const pad = w * .054, width = w - pad * 2, foot = h - bottom
  const base = Math.min(w, h)
  const dark = variant === 'step'
  ctx.save()
  try {
    // The summary carries both lines below the picture. Raise the image so
    // the taller footer doesn't cover the main subject. Never stretch it.
    const offset = variant === 'summary' ? Math.round((top - bottom) / 2) : 0
    ctx.drawImage(image, 0, offset)
    rect(ctx, dark ? ink : paper, 0, 0, w, top)
    masthead(ctx, design, pad, mast, dark)
    const area = top - mast
    if (variant === 'cover') {
      textBox(ctx, heading, { x: pad, y: mast, w: width, h: area * .84 },
        { family, ink, size: base * .123, align: 'center' })
      rect(ctx, ink, 0, foot, w, bottom)
      rect(ctx, accent, w * .44, foot, w * .12, base * .008)
      textBox(ctx, caption, { x: pad, y: foot + bottom * .13, w: width, h: bottom * .74 },
        { family, ink: paper, size: base * .054, align: 'center', weight: 600 })
    } else if (variant === 'step') {
      const panel = area * .81, side = Math.min(width * .21, panel * 1.27)
      textBox(ctx, design.index ? number(design.index) : '→', { x: pad, y: mast, w: side, h: panel },
        { family: 'sans', ink: paper, size: panel, align: 'center' })
      rect(ctx, accent, pad + side + base * .02, mast + panel * .13, base * .006, panel * .74)
      const offset = side + base * .06
      textBox(ctx, heading, { x: pad + offset, y: mast, w: width - offset, h: panel },
        { family, ink: paper, size: base * .096 })
      rect(ctx, paper, 0, foot, w, bottom)
      const inset = base * .042
      rect(ctx, accent, pad, foot + bottom * .20, base * .01, bottom * .6)
      textBox(ctx, caption, { x: pad + inset, y: foot + bottom * .14, w: width - inset, h: bottom * .72 },
        { family, ink, size: base * .052, weight: 600 })
    } else if (variant === 'knowledge') {
      const withPoints = design.points.length > 0
      const panel = area * (withPoints ? .46 : .79)
      textBox(ctx, heading, { x: pad, y: mast, w: width, h: panel },
        { family, ink, size: base * .094, align: 'center' })
      if (withPoints) points(ctx, design, mast + area * .53, area * .39, pad)
      rect(ctx, tint, 0, foot, w, bottom)
      textBox(ctx, caption, { x: pad, y: foot + bottom * .12, w: width, h: bottom * .76 },
        { family, ink, size: base * .052, weight: 600, align: 'center' })
    } else {
      rect(ctx, ink, 0, foot, w, bottom)
      const inset = base * .022
      rect(ctx, accent, pad, foot + bottom * .1, w * .088, inset * .35)
      textBox(ctx, heading, { x: pad, y: foot + bottom * .17, w: width, h: bottom * .32 },
        { family, ink: paper, size: base * .084 })
      textBox(ctx, caption, { x: pad, y: foot + bottom * .56, w: width, h: bottom * .34 },
        { family, ink: tint, size: base * .05, weight: 500 })
    }
  } finally { ctx.restore() }
}
