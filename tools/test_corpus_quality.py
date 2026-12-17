"""使用合成条款片段和虚构凭据测试，示例不能用于授权声明。"""

import unittest

from corpus_quality import grade, has_credentials, inspect_file


MIT = (
    b"Permission is hereby granted, free of charge, to deal in the Software without restriction.\n"
    b"The above copyright notice ... all copies or substantial portions.\n"
    b"The software is provided 'as is'."
)
BSD = (
    b"Redistribution and use in source and binary forms, with or without modification.\n"
    b"Redistributions of source code must retain ... Redistributions in binary form must reproduce ...\n"
    b"Neither the name ... be used to endorse or promote ... Software is provided 'as is'."
)
APACHE = (
    b"Apache License Version 2.0\nTerms and conditions for use ... Grant of Copyright License.\n"
    b"Grant of Patent License ... Redistribution ... Limitation of Liability.\nEnd of terms and conditions."
)
BODY = b"int ready(int flags) { return (flags & 1) != 0; }"


class FileQualityTests(unittest.TestCase):
    def test_supported_licenses_and_bom(self):
        for name, terms in [("MIT", MIT), ("BSD-3-Clause", BSD), ("Apache-2.0", APACHE)]:
            with self.subTest(name=name):
                source = b"/* SPDX-License-Identifier: " + name.encode() + b" */ \r\n" + BODY
                self.assertEqual(inspect_file(b"\xef\xbb\xbf" + source, name, terms), source.decode())
                inline = b"/*\n * " + terms.replace(b"\n", b"\n * ") + b"\n */\n" + BODY
                self.assertEqual(inspect_file(inline, name, inline), inline.decode())
                self.assertEqual(inspect_file(inline, name, b""), inline.decode())

    def test_bsd_variants_not_interchangeable(self):
        bsd2 = BSD.split(b"Neither")[0] + (
            b"Provided by the copyright holders and contributors as is. Implied warranties. "
            b"Loss of use, business interruption. Possibility of such damage.")
        header = b"/* " + bsd2 + b" */\n" + BODY
        self.assertEqual(inspect_file(header, "BSD-2-Clause", header), header.decode())
        for source, expected, terms in [
                (BODY, "BSD-2-Clause", BSD), (header, "BSD-3-Clause", BSD),
                (BODY, "BSD-2-Clause", bsd2 + b" Neither the name"),
                (BODY, "BSD-2-Clause", bsd2 + b" All advertising materials"),
                (BODY, "BSD-2-Clause", bsd2 + b" BSD-3-Clause"),
                (BODY, "BSD-3-Clause", bsd2), (BODY, "MIT", bsd2)]:
            with self.assertRaises(ValueError):
                inspect_file(source, expected, terms)

    def test_reject_ambiguous_or_absent_terms(self):
        tag = b"// SPDX-License-Identifier: MIT\n"
        for data, name, terms in [
            (BODY, "unknown", MIT), (BODY, "MIT", BSD), (BODY, "BSD-3-Clause", MIT),
            (tag + BODY, "MIT", tag), (tag + BODY, "Apache-2.0", APACHE),
            (tag + tag + BODY, "MIT", MIT), (BODY + b"\n/* " + MIT + b" */", "MIT", b""),
            (b"// SPDX-License-Identifier: MIT OR BSD-3-Clause\n" + BODY, "MIT", MIT),
            (b"// Proprietary\n" + BODY, "MIT", MIT),
            (BODY, "MIT", MIT + b"\nOther files under GPL-3.0-only"),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                inspect_file(data, name, terms)

    def test_reject_non_source_and_secrets_without_logging_content(self):
        for data in [
            b"", b"\xff", b"\0binary", b"// This file is auto-generated\n" + BODY,
            b"/* DO NOT EDIT */\n" + BODY, b"-----BEGIN EC " + b"PRIVATE KEY-----",
            b"ghp_" + b"A" * 36, b'const char *password = "made-up-password";',
            b"version https://git-lfs.github.com/spec/v1",
        ]:
            with self.assertRaises(ValueError) as caught:
                inspect_file(data, "MIT", MIT)
            if data:
                self.assertNotIn(data.decode(errors="replace"), str(caught.exception))

    def test_review_text(self):
        self.assertTrue(has_credentials("Authorization: Bearer " + "x" * 24))
        self.assertTrue(has_credentials("api_key=" + "x" * 24))
        self.assertFalse(has_credentials("Mention the api_key placeholder, not a credential."))

    def test_block_scores(self):
        for code in ["void init(void) { /* empty */ }", "int run(void) {return 0;}",
                     "void off(void){stop();}", "int read(void) {return -ENOSYS;}",
                     "void loop(void) {\n" + "work();\n" * 350 + "}",
                     "module shell(input clk); endmodule"]:
            score, reasons = grade({"code": code})
            self.assertLess(score, 60)
            self.assertGreaterEqual(score, 0)
            self.assertTrue(reasons)
        for code in [
            "int value(int n){if (n < 0) return 0; return scale(n);}",
            "module ff(input clk, d, output logic q); always_ff @(posedge clk) q <= d; endmodule",
        ]:
            score, _ = grade({"code": code, "context": "Example"})
            self.assertGreaterEqual(score, 60)
            self.assertLessEqual(score, 100)


if __name__ == "__main__":
    unittest.main()
