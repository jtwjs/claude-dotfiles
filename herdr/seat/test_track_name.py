"""트랙 칸 이름: 둘째 구현 세션(`<트랙>-impl2`)을 열고 읽기 (입출력 없음).

하네스 sdd 나눔 모드는 병렬 갈래마다 구현 세션을 따로 연다. 이름은 `-impl` · `-impl2`(하네스 ADR-038 결정 8).
파이썬 3.9에서도 돈다.
"""
from __future__ import annotations

import unittest

import seat


class Given_칸_이름을_가를_때(unittest.TestCase):
    def test_둘째_구현_이름도_구현_역할로_읽는다(self):
        self.assertEqual(seat._name_role("claude-harness-hfp-impl2"), ("claude-harness-hfp", "구현"))

    def test_첫째_구현과_검증은_그대로_읽는다(self):
        self.assertEqual(seat._name_role("a-impl"), ("a", "구현"))
        self.assertEqual(seat._name_role("a-verify"), ("a", "검증"))

    def test_역할_꼬리가_없으면_역할이_없다(self):
        self.assertEqual(seat._name_role("conductor-seat"), ("conductor-seat", None))
        self.assertEqual(seat._name_role("a-implx"), ("a-implx", None))


class Given_track_칸_이름을_지을_때(unittest.TestCase):
    def test_n이_없으면_트랙_역할이다(self):
        self.assertEqual(seat._track_name("a", "impl", ["--model", "x"]), "a-impl")

    def test_n이_트랙_impl_숫자면_그_이름이다(self):
        for args in (["-n", "a-impl2"], ["--name", "a-impl2"], ["--name=a-impl2"]):
            with self.subTest(args=args):
                self.assertEqual(seat._track_name("a", "impl", ["--effort", "low", *args]), "a-impl2")

    def test_n이_꼴에_안_맞으면_트랙_역할이다(self):
        for n in ("a-card", "b-impl2", "a-impl-x", "a-verify2"):
            with self.subTest(n=n):
                self.assertEqual(seat._track_name("a", "impl", ["-n", n]), "a-impl")
        self.assertEqual(seat._track_name("a", "verify", ["-n", "a-verify2"]), "a-verify")


if __name__ == "__main__":
    unittest.main()
