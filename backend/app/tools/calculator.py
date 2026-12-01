import ast
import math
import operator
import time
from typing import Any, Callable, Dict

from app.models.schemas import ToolResult
from app.tools.base import BaseTool

_BINARY_OPERATORS: Dict[type, Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_UNARY_OPERATORS: Dict[type, Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCTIONS: Dict[str, Callable[..., float]] = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "pow": pow,
    "sqrt": math.sqrt,
    "log": math.log,
    "log10": math.log10,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "ceil": math.ceil,
    "floor": math.floor,
}

_SAFE_CONSTANTS: Dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}


class CalculatorTool(BaseTool):
    """Safe AST-based mathematical calculator tool with strict input validation."""

    name = "calculator"
    description = (
        "Evaluate mathematical expressions safely. "
        "Input: {'expression': str} (e.g., '(1250 - 980) / 980 * 100' or 'sqrt(144) + 5')."
    )

    def _eval_node(self, node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return self._eval_node(node.body)
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                return float(node.value)
            raise ValueError(f"Unsupported constant: {node.value!r}")
        if isinstance(node, ast.Name):
            if node.id in _SAFE_CONSTANTS:
                return _SAFE_CONSTANTS[node.id]
            raise ValueError(f"Unknown identifier: '{node.id}'")
        if isinstance(node, ast.BinOp):
            op_fn = _BINARY_OPERATORS.get(type(node.op))
            if op_fn is None:
                raise ValueError(f"Unsupported binary operator: {type(node.op).__name__}")
            left = self._eval_node(node.left)
            right = self._eval_node(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 1000:
                raise ValueError("Exponent too large (max magnitude 1000).")
            return float(op_fn(left, right))
        if isinstance(node, ast.UnaryOp):
            op_fn = _UNARY_OPERATORS.get(type(node.op))
            if op_fn is None:
                raise ValueError(f"Unsupported unary operator: {type(node.op).__name__}")
            return float(op_fn(self._eval_node(node.operand)))
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in _SAFE_FUNCTIONS:
                func_name = getattr(node.func, "id", type(node.func).__name__)
                raise ValueError(f"Unsupported function: '{func_name}'")
            if node.keywords:
                raise ValueError("Keyword arguments are not supported in calculator expressions.")
            args = [self._eval_node(arg) for arg in node.args]
            return float(_SAFE_FUNCTIONS[node.func.id](*args))
        raise ValueError(f"Unsupported expression syntax: {type(node).__name__}")

    async def execute(self, tool_input: Dict[str, Any]) -> ToolResult:
        start = time.perf_counter()

        raw_expr = tool_input.get("expression")
        if not isinstance(raw_expr, str) or not raw_expr.strip():
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error="Calculator input must include a non-empty 'expression' string.",
                error_type="invalid_input",
                duration_ms=round(elapsed, 2),
            )

        expr = raw_expr.strip()
        # Normalize common unicode math symbols or commas
        normalized = expr.replace("×", "*").replace("÷", "/").replace("^", "**")

        try:
            tree = ast.parse(normalized, mode="eval")
            value = self._eval_node(tree)
            if math.isnan(value) or math.isinf(value):
                raise ValueError("Calculation produced a non-finite number (NaN or Infinity).")
        except ZeroDivisionError:
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Division by zero in expression: '{expr}'.",
                error_type="invalid_input",
                duration_ms=round(elapsed, 2),
            )
        except (SyntaxError, ValueError, TypeError, OverflowError) as exc:
            elapsed = (time.perf_counter() - start) * 1000
            return ToolResult(
                success=False,
                tool=self.name,
                error=f"Invalid mathematical expression '{expr}': {exc}",
                error_type="invalid_input",
                duration_ms=round(elapsed, 2),
            )

        elapsed = (time.perf_counter() - start) * 1000
        # Format cleanly: integer if exact, otherwise rounded to 6 significant decimals
        formatted = str(int(value)) if value.is_integer() else f"{value:.6g}"
        return ToolResult(
            success=True,
            tool=self.name,
            data={
                "expression": expr,
                "result": int(value) if value.is_integer() else round(value, 6),
                "formatted_result": formatted,
            },
            duration_ms=round(elapsed, 2),
        )
