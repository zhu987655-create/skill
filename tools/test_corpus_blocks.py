"""仅使用合成的源码文本，不编译、不运行样本。"""

import unittest

from corpus_blocks import extract_blocks, fingerprint


class Extraction(unittest.TestCase):
    def test_comments_macros_and_line_ranges(self):
        text = r'''#define DEFINE() \
static int fake(void) {return 1;}
/* void false_match() {} */
int declared(int x);
/** Apply a callback. */
static inline int
apply(int (*fn)(int), int x)
{
    if (x) { return fn(x); }
    /* } */ const char *s = "void fake() {\" }";
    return s[0] == '}';
}
// Last definition
int empty(void) {} int next(void){return 3;}
int broken(void){
'''
        blocks = extract_blocks(text, "driver.H")
        self.assertEqual([b["name"] for b in blocks], ["apply", "empty", "next"])
        self.assertEqual(blocks[0], {
            "name": "apply", "start": 6, "end": 12, "context": "/** Apply a callback. */",
            "code": "\n".join(text.splitlines()[5:12]),
        })
        self.assertEqual(blocks[1]["context"], "// Last definition")
        self.assertEqual(blocks[2]["code"], "int next(void){return 3;}")
        self.assertEqual(blocks[2]["context"], "")
        self.assertEqual(extract_blocks(text, "notes.md"), [])

    def test_cpp_class_namespace_and_literals(self):
        text = '''namespace io {
class Pin { public: inline bool get() const { return true; } };
void Pin::send() noexcept { auto s = R"lit(" } void fake() {})lit"; }
auto fun = [](int x) {return x;};
extern "C" { __attribute__((weak)) void IRQ_Handler(void) {} }
}'''
        blocks = extract_blocks(text, "io.cpp")
        self.assertEqual([b["name"] for b in blocks], ["get", "Pin::send", "IRQ_Handler"])
        self.assertTrue(blocks[1]["code"].endswith('lit"; }'))

    def test_crlf_and_context(self):
        text = 'void f(); // not documentation\r\n/// aa\r\n/// bb\r\nvoid g()\r\n{}\r\n'
        item, = extract_blocks(text, "file.c")
        self.assertEqual((item["start"], item["end"]), (4, 5))
        self.assertEqual(item["context"], "/// aa\r\n/// bb")
        self.assertEqual(item["code"], "void g()\r\n{}")
        item, = extract_blocks("/*" + "a" * 2500 + "*/\nint g(){}", "file.c")
        self.assertLessEqual(len(item["context"]), 1200)

    def test_conditional_branches_share_tail(self):
        text = """int choose(int x) {
#if SMALL
    if (x > 1) {
#elif MEDIUM
    if (x > 10) {
#else
# if FAST
    if (x > 50) {
# else
    if (x > 100) {
# endif
#endif
        return 1;
    }
    return 0;
}
int after(void) { return 2; }
"""
        first, tail = extract_blocks(text, "selector.c")
        self.assertEqual((first["name"], first["end"]), ("choose", 16))
        self.assertEqual(first["code"], text.split("\nint after")[0])
        self.assertEqual((tail["name"], tail["start"]), ("after", 17))

    def test_ambiguous_branch_does_not_capture_next_function(self):
        text = """void ambiguous(void) {
#ifdef OPTIONAL
    if (ready) {
#endif
    send();
}
#if FEATURE
void enabled(void) {}
#else
void fallback(void) {}
#endif
void finished(void) {}
"""
        self.assertEqual([r["name"] for r in extract_blocks(text, "a.c")],
                         ["enabled", "fallback", "finished"])

    def test_repeated_condition_around_paired_braces(self):
        text = """void start(void) {
#if defined(PORT_B) && defined(PORT_C)
    if (ready()) {
#endif
        if (idle()) { enable(); }
#if defined(PORT_B) && defined(PORT_C)
    }
#endif
}
void next(void) {}
"""
        first, tail = extract_blocks(text, "switch.c")
        self.assertEqual((first["name"], first["start"], first["end"]), ("start", 1, 9))
        self.assertEqual(first["code"], text.split("\nvoid next")[0])
        self.assertEqual(tail["name"], "next")

    def test_repeated_condition_rejects_ambiguous_pairs(self):
        for guard, middle in (("defined(Y)", "run();"), ("defined(X)", "#undef X"),
                              ("defined(X)", "#define X 1"), ("defined(X)", "#include <x.h>")):
            text = ("void ambiguous(void) {\n#if defined(X)\nif (ok) {\n#endif\n"
                    + middle + "\n#if " + guard + "\n}\n#endif\n}\nvoid after(void) {}")
            with self.subTest(guard=guard, middle=middle):
                self.assertEqual([b["name"] for b in extract_blocks(text, "a.c")], ["after"])
        prefix = "void broken(void) {\n#if defined(X)\n{\n#endif\n"
        for tail in ("run();", "run();\n#if defined(X)\n}\n}", "run();\n#if defined(X)\n}\n#endif\n",
                     "if (ok) {\n#if defined(X)\n}\n#endif\n}"):
            with self.subTest(tail=tail):
                self.assertEqual(extract_blocks(prefix + tail, "broken.c"), [])

    def test_single_name_in_section_macro(self):
        text = "int RAM_SECTION(copy_bytes)(void *dst, unsigned n) {return n;}"
        item, = extract_blocks(text, "section.c")
        self.assertEqual(item["name"], "copy_bytes")
        self.assertEqual(item["code"], text)

    def test_sv(self):
        text = r'''`define HIDDEN \
module hidden; endmodule
// counter
module automatic count #(parameter W = 8) (input clk);
    initial $display("endmodule");
    assign value = 8'h03; /* endmodule */
endmodule : count
module aux; endmodule
module truncated;
'''
        blocks = extract_blocks(text, "counter.sv")
        self.assertEqual([b["name"] for b in blocks], ["count", "aux"])
        self.assertEqual((blocks[0]["start"], blocks[0]["end"]), (4, 7))
        self.assertTrue(blocks[0]["code"].endswith("endmodule : count"))
        self.assertEqual(blocks[0]["context"], "// counter")

    def test_fingerprint(self):
        self.assertEqual(fingerprint("int/**/f(){return 0;}"), fingerprint("int f () { // yes\n return 0 ; }"))
        self.assertEqual(len(fingerprint("x")), 64)
        for a, b in [("long i", "longi"), ("a + +b", "a++b"), ("x * * y", "x *= y"),
                     ('"a   b"', '"a b"'), ('"/*a*/"', '""'), ("' '", "'a'"),
                     ("module a; x=4'hA; endmodule", "module a; x=4'hB; endmodule")]:
            self.assertNotEqual(fingerprint(a), fingerprint(b))


if __name__ == "__main__":
    unittest.main()
