// Prints each string a PDF page shows (operators Tj and TJ) with the style
// it is printed in: "<page>\t<style>\t<text>", style I (italics: a slanted
// text matrix, or a font named Italic or Oblique), B (a font named Bold) or
// N. PDFKit loses the slant of the synthetic italics the ANC uses for the
// optional accounts of the list of accounts; this reads the content stream.
// Text in a simple font is read as Latin-1, enough for account numbers.
import Foundation
import CoreGraphics
let a = CommandLine.arguments
guard let doc = CGPDFDocument(URL(fileURLWithPath: a[1]) as CFURL) else { fatalError("cannot open \(a[1])") }
final class State { var slant: CGFloat = 0; var font = ""; var page = 0; var out = ""; var cs: CGPDFContentStreamRef? = nil }
let st = State()
func latin1(_ s: CGPDFStringRef) -> String {
  let n = CGPDFStringGetLength(s)
  guard let p = CGPDFStringGetBytePtr(s) else { return "" }
  return String(bytes: UnsafeBufferPointer(start: p, count: n), encoding: .isoLatin1) ?? ""
}
func baseFont(_ name: String) -> String {
  guard let cs = st.cs, let obj = CGPDFContentStreamGetResource(cs, "Font", name) else { return name }
  var dict: CGPDFDictionaryRef? = nil
  guard CGPDFObjectGetValue(obj, .dictionary, &dict), let d = dict else { return name }
  var base: UnsafePointer<CChar>? = nil
  return CGPDFDictionaryGetName(d, "BaseFont", &base) && base != nil ? String(cString: base!) : name
}
func emit(_ text: String) {
  let t = text.replacingOccurrences(of: "\t", with: " ").replacingOccurrences(of: "\n", with: " ").replacingOccurrences(of: "\r", with: " ")
  if t.trimmingCharacters(in: .whitespaces).isEmpty { return }
  let f = st.font.lowercased()
  let style = (abs(st.slant) > 0.05 || f.contains("italic") || f.contains("oblique")) ? "I" : f.contains("bold") ? "B" : "N"
  st.out += "\(st.page)\t\(style)\t\(t)\n"
}
let table = CGPDFOperatorTableCreate()!
CGPDFOperatorTableSetCallback(table, "Tm") { scn, _ in
  var v = [CGPDFReal](repeating: 0, count: 6)
  for i in (0..<6).reversed() { CGPDFScannerPopNumber(scn, &v[i]) }
  st.slant = v[2]
}
CGPDFOperatorTableSetCallback(table, "BT") { _, _ in st.slant = 0 }
CGPDFOperatorTableSetCallback(table, "Tf") { scn, _ in
  var size: CGPDFReal = 0
  CGPDFScannerPopNumber(scn, &size)
  var name: UnsafePointer<CChar>? = nil
  if CGPDFScannerPopName(scn, &name), let n = name { st.font = baseFont(String(cString: n)) }
}
CGPDFOperatorTableSetCallback(table, "Tj") { scn, _ in
  var s: CGPDFStringRef? = nil
  if CGPDFScannerPopString(scn, &s), let s = s { emit(latin1(s)) }
}
CGPDFOperatorTableSetCallback(table, "TJ") { scn, _ in
  var arr: CGPDFArrayRef? = nil
  guard CGPDFScannerPopArray(scn, &arr), let arr = arr else { return }
  var text = ""
  for i in 0..<CGPDFArrayGetCount(arr) {
    var s: CGPDFStringRef? = nil
    if CGPDFArrayGetString(arr, i, &s), let s = s { text += latin1(s) }
  }
  emit(text)
}
for p in 1...doc.numberOfPages {
  guard let page = doc.page(at: p) else { continue }
  st.page = p
  let cs = CGPDFContentStreamCreateWithPage(page)
  st.cs = cs
  let scanner = CGPDFScannerCreate(cs, table, nil)
  CGPDFScannerScan(scanner)
}
FileManager.default.createFile(atPath: a[2], contents: st.out.data(using: .utf8))
