#import "@preview/quill:0.8.0": *

#set page(width: auto, height: auto, margin: 2pt, fill: none)

#let fold-umbrella = false

#let dark = "dark" in sys.inputs
#let paint = if dark { rgb("#e8e8e8") } else { rgb("#0c0245") }
#let fill = if dark { black } else { white }
#let stroke = stroke(thickness: 1pt, miter-limit: 5, paint: paint)

#quantum-circuit(
  wire: stroke,
  fill: fill,
  scale: 200%,
  circuit-padding: (top: 35pt, bottom: 14pt, left: 5pt, right: 8pt),
  1,
  text(weight: 600)[H],
  ctrl(),
  1,
  [\ ],
  2,
  ctrl(),
  meter(),
  annotate(2.5, (0.5, 1.5), z: "above", (x, (y1, y2)) => (
    content: {
      let radius = 45pt
      let edge-y = y1 - 20pt
      let tip-y = edge-y - 20pt
      let fold-y = edge-y + 6pt
      let right-fold = (x + radius / 2 + 3pt, fold-y)
      let left-fold = (x - radius / 2 + 3pt, fold-y)
      let tip = (x, tip-y)
      let bottom = (x + 3pt, edge-y + 8pt)
      set curve(stroke: stroke, fill: fill)

      place(curve(
        curve.move((x, y1 - 14pt)),
        curve.line((x, y2 + 10pt)),
        curve.cubic(
          (x, y2 + 20pt),
          (x - 5pt, y2 + 20pt),
          (x - 10pt, y2 + 20pt),
        ),
        curve.cubic(auto, (x - 20pt, y2 + 20pt), (x - 20pt, y2 + 10pt)),
        fill: none,
      ))
      let open = curve(
        curve.move((x - radius, edge-y)),
        curve.quad((x - 20pt, tip-y + 0pt), tip),
        curve.quad((x + 20pt, tip-y + 0pt), (x + radius, edge-y)),
        curve.quad((x + radius / 4 * 3, edge-y - 4pt), right-fold),
        curve.quad((x + radius / 4, edge-y - 4pt), bottom),
        curve.quad((x - radius / 4, edge-y - 4pt), left-fold),
        curve.quad((x - radius / 4 * 3, edge-y - 4pt), (x - radius, edge-y)),
        curve.close(mode: "straight"),
        curve.move(tip),
        curve.quad((x + radius / 2.9, fold-y - 20pt), right-fold),
        curve.move(left-fold),
        curve.quad((x - radius / 2.9, fold-y - 20pt), tip),
        curve.move(bottom),
        curve.line(tip),
      )
      radius = 7pt
      edge-y = 20pt
      let fold-y = 24pt
      let right-fold = (x + radius / 2 + 1pt, fold-y)
      let left-fold = (x - radius / 2 + 1pt, fold-y)
      let bottom = (x + 1pt, edge-y + 8pt)
      let folded = curve(
        curve.move((x - radius, edge-y)),
        curve.quad(none, tip),
        curve.quad(none, (x + radius, edge-y)),
        curve.quad((x + radius / 4 * 3, edge-y - 4pt), right-fold),
        curve.quad((x + radius / 4, edge-y - 4pt), bottom),
        curve.quad((x - radius / 4, edge-y - 4pt), left-fold),
        curve.quad((x - radius / 4 * 3, edge-y - 4pt), (x - radius, edge-y)),
        curve.close(mode: "straight"),
        curve.move(right-fold),
        curve.quad((x + radius / 2.9, fold-y - 20pt), tip),
        curve.move(left-fold),
        curve.quad((x - radius / 2.9, fold-y - 20pt), tip),
        curve.move(bottom),
        curve.line(tip),
      )
      place(if fold-umbrella { folded } else { open })
    },
  )),
)
