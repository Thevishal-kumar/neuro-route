import ast
import math
import operator
import re
import time
from typing import Any, Dict

_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}

_SAFE_FUNCS = {
    "sqrt": math.sqrt,
    "abs": abs,
    "round": round,
    "pow": pow,
    "min": min,
    "max": max,
    "log": math.log,
    "log10": math.log10,
}

_SAFE_CONSTS = {
    "pi": math.pi,
    "e": math.e,
}


def _eval_ast(node: ast.AST) -> float:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return float(node.value)
    if isinstance(node, ast.Name) and node.id in _SAFE_CONSTS:
        return float(_SAFE_CONSTS[node.id])
    if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
        if isinstance(node.op, ast.Pow):
            right = _eval_ast(node.right)
            if abs(right) > 1000:
                raise ValueError("Exponent out of safe bounds")
            return _SAFE_OPS[type(node.op)](_eval_ast(node.left), right)
        return _SAFE_OPS[type(node.op)](_eval_ast(node.left), _eval_ast(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
        return _SAFE_OPS[type(node.op)](_eval_ast(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS:
        args = [_eval_ast(a) for a in node.args]
        return float(_SAFE_FUNCS[node.func.id](*args))
    raise ValueError(f"Unsupported or unsafe expression node: {type(node).__name__}")


def _extract_math_candidate(query: str) -> str:
    # Match expressions with digits, operators, parentheses, or allowlisted math functions
    m = re.search(
        r"((?:sqrt|abs|round|pow|min|max|log10|log)?\s*\(?[\d\.\+\-\*\/\%\^\(\)\s,]+\)?)",
        query,
        re.IGNORECASE,
    )
    if not m:
        return ""
    candidate = m.group(1).strip().replace("^", "**")
    if re.search(r"\d", candidate) and re.search(r"[\+\-\*\/]|sqrt|pow|log", candidate, re.IGNORECASE):
        return candidate
    return ""


class SafeToolExecutor:
    """Executes deterministic calculator, percentage, unit conversion, and CAGR operations safely."""

    def execute(self, query: str) -> Dict[str, Any]:
        start = time.perf_counter()
        q_lower = query.lower()

        # 1. CAGR: "compound annual growth rate from X to Y over N years"
        if "compound annual growth rate" in q_lower or "cagr" in q_lower:
            nums = [float(n.replace(",", "")) for n in re.findall(r"\b\d[\d,]*(?:\.\d+)?\b", q_lower)]
            if len(nums) >= 3:
                start_val, end_val, years = nums[0], nums[1], nums[2]
                if start_val > 0 and years > 0:
                    cagr = ((end_val / start_val) ** (1.0 / years) - 1.0) * 100.0
                    return {
                        "tool": "financial_calculator",
                        "success": True,
                        "result": f"{cagr:.2f}%",
                        "details": f"CAGR = (({end_val}/{start_val})^(1/{years}) - 1) * 100 = {cagr:.4f}%",
                        "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                    }

        # 2. Percentage: "15% of 2400"
        pct_match = re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*([\d,]+(?:\.\d+)?)", q_lower)
        if pct_match:
            pct = float(pct_match.group(1))
            base = float(pct_match.group(2).replace(",", ""))
            val = (pct / 100.0) * base
            return {
                "tool": "percentage_calculator",
                "success": True,
                "result": str(round(val, 6)),
                "details": f"{pct}% of {base} = {val}",
                "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
            }

        # 3. Common unit conversions
        conv_match = re.search(
            r"convert\s+(\d+(?:\.\d+)?)\s*(km|kilometres|kilometers|m|meters|metres|kg|kilograms|g|grams|gb|mb|c|celsius|f|fahrenheit)\s+(?:to|in)\s+(km|kilometres|kilometers|m|meters|metres|kg|kilograms|g|grams|gb|mb|c|celsius|f|fahrenheit)\b",
            q_lower,
        )
        if conv_match:
            amt = float(conv_match.group(1))
            src = conv_match.group(2)
            dst = conv_match.group(3)
            norm = {
                "km": "km", "kilometres": "km", "kilometers": "km",
                "m": "m", "meters": "m", "metres": "m",
                "kg": "kg", "kilograms": "kg", "g": "g", "grams": "g",
                "gb": "gb", "mb": "mb",
                "c": "c", "celsius": "c", "f": "f", "fahrenheit": "f",
            }
            s_u, d_u = norm[src], norm[dst]
            factors = {
                ("km", "m"): amt * 1000.0,
                ("m", "km"): amt / 1000.0,
                ("kg", "g"): amt * 1000.0,
                ("g", "kg"): amt / 1000.0,
                ("gb", "mb"): amt * 1024.0,
                ("mb", "gb"): amt / 1024.0,
                ("c", "f"): (amt * 9.0 / 5.0) + 32.0,
                ("f", "c"): (amt - 32.0) * 5.0 / 9.0,
            }
            if (s_u, d_u) in factors:
                converted = round(factors[(s_u, d_u)], 6)
                return {
                    "tool": "unit_converter",
                    "success": True,
                    "result": f"{converted} {d_u}",
                    "details": f"Converted {amt} {s_u} -> {converted} {d_u}",
                    "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                }

        # 4. General AST-validated arithmetic (supports parentheses + safe functions)
        expr = _extract_math_candidate(query)
        if expr:
            try:
                tree = ast.parse(expr, mode="eval")
                val = _eval_ast(tree.body)
                return {
                    "tool": "ast_calculator",
                    "success": True,
                    "result": str(round(val, 6)),
                    "details": f"Evaluated '{expr}' = {val}",
                    "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                }
            except Exception as exc:
                return {
                    "tool": "ast_calculator",
                    "success": False,
                    "result": "",
                    "details": str(exc),
                    "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
                }

        return {
            "tool": "ast_calculator",
            "success": True,
            "result": "No explicit arithmetic expression detected; symbolic reasoning delegated to model.",
            "details": "Fallback",
            "latency_ms": round((time.perf_counter() - start) * 1000.0, 2),
        }
