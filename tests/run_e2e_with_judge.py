"""
Run E2E tests with LLM judge evaluation.
Executes all E2E tests and evaluates results with OpenAI LLM.
"""

import asyncio
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import openai


class LLMJudge:
    """LLM Judge for E2E test evaluation."""

    def __init__(self):
        self.client = openai.OpenAI() if os.getenv("OPENAI_API_KEY") else None

    def evaluate_test_results(
        self,
        test_name: str,
        test_file_path: Path,
        results_data: dict[str, Any],
        expectations_content: str,
    ) -> dict[str, Any]:
        """Evaluate test results using LLM judge."""
        if not self.client:
            return {"error": "OPENAI_API_KEY not set, skipping LLM judge evaluation"}

        # Read test source code
        with Path(test_file_path).open() as f:
            test_code = f.read()

        # Prepare evaluation prompt
        prompt = f"""
You are an expert QA engineer evaluating E2E tests for DCMAIDBOT.

Test Name: {test_name}
Test Execution Time: {datetime.now().isoformat()}

Test Source Code:
```python
{test_code[:4000]}  # Limit to avoid token limits
```

Test Results Data:
```json
{json.dumps(results_data, indent=2)[:3000]}
```

Test Expectations:
{expectations_content[:2000]}

Evaluation Criteria:
1. Test Realism - Are tests checking real behavior vs synthetic checks?
2. DoD Coverage - Does test validate actual Definition of Done criteria?
3. Feature Coverage - Are all required features properly tested?
4. Data Validation - Does test validate actual data storage and retrieval?
5. Risk Assessment - Could these tests be faked or are they genuine?

Provide evaluation with these scores (0-100):
- Confidence: How confident are you in your evaluation?
- Acceptance: Does the test meet acceptance criteria?
- Risk: Is there risk this is synthetic or fake?

Also provide:
- Detailed verdict
- Specific recommendations
- Issues found in test design
- Issues found in test results
"""

        try:
            response = self.client.chat.completions.create(
                model="gpt-4o",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=1500,
                temperature=0.3,
            )

            evaluation_text = response.choices[0].message.content

            # Extract scores from evaluation (simplified extraction)
            return {
                "timestamp": datetime.now().isoformat(),
                "test_name": test_name,
                "llm_judge_evaluation": evaluation_text,
                "raw_response": evaluation_text,
                # Note: In a real implementation, you'd parse scores more robustly
                "confidence": self._extract_score(evaluation_text, "Confidence"),
                "acceptance": self._extract_score(evaluation_text, "Acceptance"),
                "risk": self._extract_score(evaluation_text, "Risk"),
            }

        except Exception as e:
            return {
                "error": f"LLM evaluation failed: {e!s}",
                "timestamp": datetime.now().isoformat(),
                "test_name": test_name,
            }

    def _extract_score(self, text: str, metric: str) -> float:
        """Extract score from evaluation text."""
        import re

        pattern = f"{metric}.*?(\\d+)"
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            score = int(match.group(1))
            return min(100, max(0, score))  # Ensure 0-100 range
        return 50.0  # Default if not found


async def run_e2e_test(test_file: str) -> dict[str, Any]:
    """Run a single E2E test and capture results."""
    print(f"\n{'=' * 60}")
    print(f"Running E2E Test: {test_file}")
    print(f"{'=' * 60}")

    test_path = Path(test_file)
    results_dir = Path(__file__).parent.parent / "test_results"
    results_dir.mkdir(exist_ok=True)

    # Run the test using pytest
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        str(test_path),
        "-v",
        "--tb=short",
        f"--json-report-file={results_dir / f'{test_path.stem}_report.json'}",
    ]

    process = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )

    stdout, stderr = await process.communicate()

    # Parse test results
    result_data = {
        "test_file": str(test_path),
        "exit_code": process.returncode,
        "stdout": stdout.decode(),
        "stderr": stderr.decode(),
        "timestamp": datetime.now().isoformat(),
    }

    # Try to load JSON report if pytest-json-report is installed
    json_report_path = results_dir / f"{test_path.stem}_report.json"
    if json_report_path.exists():
        try:
            with json_report_path.open() as f:
                json_report = json.load(f)
            result_data["json_report"] = json_report
        except Exception as e:
            result_data["json_report_error"] = str(e)

    # Save raw results
    with (results_dir / f"{test_path.stem}_raw_results.json").open("w") as f:
        json.dump(result_data, f, indent=2)

    print(f"Test completed with exit code: {process.returncode}")

    return result_data


async def run_all_e2e_tests():
    """Run all E2E tests and evaluate with LLM judge."""
    print("\n" + "=" * 80)
    print("DCMAIDBOT E2E TEST EXECUTION WITH LLM JUDGE")
    print("=" * 80)

    # Get test files
    e2e_dir = Path(__file__).parent
    test_files = [
        e2e_dir / "test_conversation_journey.py",
        e2e_dir / "test_status_check.py",
        e2e_dir / "test_integrations.py",
    ]

    # Load expectations
    expectations_path = e2e_dir.parent / "data" / "expectations.txt"
    expectations_content = ""
    if expectations_path.exists():
        with expectations_path.open() as f:
            expectations_content = f.read()

    # Initialize LLM judge
    judge = LLMJudge()
    judge_results = []

    # Run each test
    for test_file in test_files:
        if not test_file.exists():
            print(f"Test file not found: {test_file}")
            continue

        # Run the test
        test_result = await run_e2e_test(test_file)

        # Evaluate with LLM judge
        judge_result = judge.evaluate_test_results(
            test_name=test_file.stem,
            test_file_path=test_file,
            results_data=test_result,
            expectations_content=expectations_content,
        )

        judge_results.append(judge_result)

        # Print immediate results
        print(f"\n--- {test_file.stem} Results ---")
        if "error" in judge_result:
            print(f"LLM Judge Error: {judge_result['error']}")
        else:
            print(f"Confidence: {judge_result.get('confidence', 'N/A')}/100")
            print(f"Acceptance: {judge_result.get('acceptance', 'N/A')}/100")
            print(f"Risk: {judge_result.get('risk', 'N/A')}/100")

    # Generate summary report
    results_dir = Path(__file__).parent.parent / "test_results"
    summary_report = {
        "execution_timestamp": datetime.now().isoformat(),
        "tests_executed": len(test_files),
        "judge_results": judge_results,
        "overall_status": "completed",
    }

    # Calculate overall metrics
    if judge_results:
        valid_results = [r for r in judge_results if "error" not in r]
        if valid_results:
            avg_confidence = sum(r.get("confidence", 0) for r in valid_results) / len(
                valid_results
            )
            avg_acceptance = sum(r.get("acceptance", 0) for r in valid_results) / len(
                valid_results
            )
            avg_risk = sum(r.get("risk", 0) for r in valid_results) / len(valid_results)

            summary_report["overall_metrics"] = {
                "average_confidence": avg_confidence,
                "average_acceptance": avg_acceptance,
                "average_risk": avg_risk,
            }

            # Determine overall verdict
            if avg_acceptance >= 80 and avg_risk <= 50:
                overall_verdict = "PASS"
            elif avg_acceptance >= 60 and avg_risk <= 70:
                overall_verdict = "CONDITIONAL"
            else:
                overall_verdict = "FAIL"

            summary_report["overall_verdict"] = overall_verdict

    # Save summary report
    with (results_dir / "e2e_summary_report.json").open("w") as f:
        json.dump(summary_report, f, indent=2)

    # Print final summary
    print("\n" + "=" * 80)
    print("E2E TEST EXECUTION SUMMARY")
    print("=" * 80)

    if "overall_verdict" in summary_report:
        verdict = summary_report["overall_verdict"]
        print(f"\nOVERALL VERDICT: {verdict}")

        if "overall_metrics" in summary_report:
            metrics = summary_report["overall_metrics"]
            print("\nMetrics:")
            print(f"  Average Confidence: {metrics['average_confidence']:.1f}/100")
            print(f"  Average Acceptance: {metrics['average_acceptance']:.1f}/100")
            print(f"  Average Risk: {metrics['average_risk']:.1f}/100")

    print(f"\nDetailed reports saved to: {results_dir}")
    print("  - Individual test results")
    print("  - e2e_summary_report.json")
    print("  - LLM judge evaluations")

    # Exit with appropriate code
    if summary_report.get("overall_verdict") == "PASS":
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_all_e2e_tests())
