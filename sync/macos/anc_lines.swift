// Prints each text line of a PDF as
// "<page>\t<class>\t<bold>\t<size>\t<x0>\t<top>\t<x1>\t<bottom>\t<text>":
// class N = black (regulation), D = blue (doctrine), G = grey or other;
// x0, top, x1, bottom: the line's box in points, from the page's top left.
// A line is cut where PDFKit ends one, and where a wide horizontal gap
// separates two runs of text on the same line (table cells).
import PDFKit
import AppKit
let a = CommandLine.arguments
let doc = PDFDocument(url: URL(fileURLWithPath: a[1]))!
var out = ""
for p in 0..<doc.pageCount {
  guard let page = doc.page(at: p), let s = page.attributedString else { continue }
  let height = page.bounds(for: .mediaBox).height
  let str = s.string as NSString
  var line = "", counts = ["N": 0, "D": 0, "G": 0], bold = 0, size = 0.0
  var box = CGRect.null, lastRight = -1.0, lastMid = -1.0
  func flush() {
    let t = line.trimmingCharacters(in: .whitespaces)
    if !t.isEmpty {
      // Most characters wins; a tie goes to D, then G, then N (a fixed order: Swift dictionaries have none).
      let c = ["N", "D", "G"].max { counts[$0]! < counts[$1]! || (counts[$0]! == counts[$1]! && $0 > $1) }!
      let f = { (v: CGFloat) in String(format: "%.1f", Double(v)) }
      out += "\(p + 1)\t\(c)\t\(bold * 2 > line.count ? 1 : 0)\t\(String(format: "%.1f", size))\t"
        + "\(f(box.minX))\t\(f(height - box.maxY))\t\(f(box.maxX))\t\(f(height - box.minY))\t\(t)\n"
    }
    line = ""; counts = ["N": 0, "D": 0, "G": 0]; bold = 0; size = 0; box = .null; lastRight = -1; lastMid = -1
  }
  s.enumerateAttributes(in: NSRange(location: 0, length: s.length)) { attrs, r, _ in
    let col = (attrs[.foregroundColor] as? NSColor)?.usingColorSpace(.deviceRGB)
    let (R, G, B) = (col?.redComponent ?? 0, col?.greenComponent ?? 0, col?.blueComponent ?? 0)
    let cls = (R < 0.15 && G < 0.15 && B < 0.15) ? "N" : (B > R + 0.2 && B > G + 0.15) ? "D" : "G"
    let f = attrs[.font] as? NSFont
    let pt = Double(f?.pointSize ?? 0)
    let isBold = (f?.fontName ?? "").lowercased().contains("bold")
    // Words, with their boxes (PDFKit's characterBounds drifts; selections do not).
    var i = r.location
    let end = r.location + r.length
    while i < end {
      let ch = str.substring(with: NSRange(location: i, length: 1))
      if ch == "\n" || ch == "\r" { flush(); i += 1; continue }
      if ch.trimmingCharacters(in: .whitespaces).isEmpty { line += ch; i += 1; continue }
      var j = i
      while j < end {
        let c = str.substring(with: NSRange(location: j, length: 1))
        if c.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty { break }
        j += 1
      }
      let word = str.substring(with: NSRange(location: i, length: j - i))
      if let b = page.selection(for: NSRange(location: i, length: j - i))?.bounds(for: page), b.width > 0 {
        // A wide gap on the same line, or a jump to another line: new cell.
        let gap = Double(b.minX) - lastRight
        if lastRight >= 0 && (abs(Double(b.midY) - lastMid) > max(pt, 4) || gap > max(pt * 1.2, 7)) { flush() }
        box = box.union(b); lastRight = Double(b.maxX); lastMid = Double(b.midY)
      }
      line += word
      counts[cls]! += word.count
      if isBold { bold += word.count }
      size = max(size, pt)
      i = j
    }
  }
  flush()
}
FileManager.default.createFile(atPath: a[2], contents: out.data(using: .utf8))
