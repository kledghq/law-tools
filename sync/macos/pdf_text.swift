// PDF to text with PDFKit (macOS): pdf_text <in.pdf> <out.txt>, one "=== page N" line before each page. Used by law-tools/sync/accords.py text.
import PDFKit
let a = CommandLine.arguments
guard let d = PDFDocument(url: URL(fileURLWithPath: a[1])) else { exit(1) }
var out = ""
for i in 0..<d.pageCount { out += "\n=== page \(i+1)\n" + (d.page(at: i)?.string ?? "") }
try! out.write(toFile: a[2], atomically: true, encoding: .utf8)
