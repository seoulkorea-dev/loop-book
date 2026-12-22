"""Replay a form-code regression with standard-library unit tests."""

import argparse
import io
import unittest


def validate_required(fields):
    """Require a title only when the form is submitted."""
    if not fields.get("title", "").strip():
        raise ValueError("제목은 필수입니다.")


def original_form(fields, *, submit):
    return {"title": fields.get("title", ""), "submitted": submit}


def first_patch(fields, *, submit):
    validate_required(fields)
    return original_form(fields, submit=submit)


def repaired_form(fields, *, submit):
    if submit:
        validate_required(fields)
    return original_form(fields, submit=submit)


def run_tests(implementation, *, include_existing):
    class FormTests(unittest.TestCase):
        def test_submit_rejects_empty_title(self):
            with self.assertRaisesRegex(ValueError, "제목은 필수입니다"):
                implementation({"title": " "}, submit=True)

        def test_submit_accepts_title(self):
            self.assertEqual(
                implementation({"title": "프로젝트 신청"}, submit=True),
                {"title": "프로젝트 신청", "submitted": True},
            )

        def test_draft_allows_empty_title(self):
            self.assertEqual(
                implementation({}, submit=False),
                {"title": "", "submitted": False},
            )

    names = ["test_submit_rejects_empty_title", "test_submit_accepts_title"]
    if include_existing:
        names.append("test_draft_allows_empty_title")
    tests = unittest.TestSuite(FormTests(name) for name in names)
    result = unittest.TextTestRunner(stream=io.StringIO()).run(tests)
    failures = [case._testMethodName for case, _ in result.failures + result.errors]
    if result.testsRun != len(names) or result.skipped:
        raise RuntimeError("필요한 검사가 누락됐습니다.")
    return result.testsRun, failures


def show(stage, implementation, include_existing):
    count, failures = run_tests(implementation, include_existing=include_existing)
    print(f"{stage}: {count - len(failures)}/{count} 통과")
    for name in failures:
        print(f"  실패: {name}")
    return failures


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy", choices=("full", "target-only"), default="full")
    args = parser.parse_args()

    initial_failures = show("수정 전", original_form, True)
    if initial_failures != ["test_submit_rejects_empty_title"]:
        return 1

    feedback = show("1차 수정", first_patch, args.policy == "full")
    if args.policy == "target-only":
        if feedback:
            return 1
        print("판정: 새 요구만 확인해 수용 후보로 분류")
        defects = show("기존 기능을 포함한 교차 확인", first_patch, True)
        return 1 if defects else 0

    if not feedback:
        print("판정: 완료")
        return 0
    if feedback != ["test_draft_allows_empty_title"]:
        print("판정: 예상 밖 실패, 확인 후 재개")
        return 1

    print("피드백: 제목 검사는 제출 경로에만 적용")
    remaining = show("2차 수정", repaired_form, True)
    print("판정: 확인 후 재개" if remaining else "판정: 완료")
    return 1 if remaining else 0


if __name__ == "__main__":
    raise SystemExit(main())
