# Math solve capability

Local problem-solving surface for algebra, calculus, and symbolic math.

## Status

- **Engine:** sympy (installed in trusted_dev sandbox packages)
- **Dynamic tool:** `math_solve` (register + test in runtime)
- **Execution:** `run_script` / tool handler — network off
- **Mode:** Build + CRUD; safe local god (not reckless)

## Supported actions

| Action | What it does | Example input |
| --- | --- | --- |
| `simplify` | Simplify expression | `(x**2 - 1)/(x - 1)` |
| `expand` | Expand polynomials/products | `(x+1)**3` |
| `factor` | Factor expression | `x**2 - 4` |
| `solve` | Solve equation / expression = 0 | `2*x**2 - 3*x - 2 = 0` |
| `diff` | Differentiate | `x**3 - 2*x` wrt `x` |
| `integrate` | Integrate | `sin(x)` wrt `x` |
| `limit` | Limit at point | `sin(x)/x` at `0` |
| `evalf` | Numeric eval | `pi**2 / 6` |
| `apart` | Partial fractions | `1/(x**2 - 1)` |
| `together` | Combine fractions | `1/x + 1/(x+1)` |
| `trigsimp` | Trig simplify | `sin(x)**2 + cos(x)**2` |
| `pretty` | Pretty-print only | any expression |

## How to use (chat)

Drop a problem in natural language or sympy syntax, e.g.:

- “solve 2x^2 - 3x - 2 = 0”
- “differentiate x^3 - 2x”
- “limit sin(x)/x as x→0”
- “integrate e^(-x^2) from -oo to oo” (may need special handling / definite form)

Forge will run `math_solve` or a sandbox script and return exact + pretty results.

## Demo baseline (verified)

- Quadratic `2x^2 - 3x - 2 = 0` → roots **2** and **-1/2**
- Numerical derivative of `x^3 - 2x` at 3 → **25**
- Mean of `[2,4,4,4,5,5,7,9]` → **5**
- `e^(iπ)` → **-1** (Euler)

## Limits / risk

- Not a CAS replacement for every contest olympiad edge case
- Free-form code execution stays sandboxed; no network
- Definite integrals / special functions may need explicit bounds in expression form
- Always prefer exact symbolic result; numeric only when asked

## Next

1. Keep tool tested on sample suite
2. Optional: log solved problems under `creator/memory/chat-log/` or a solutions item
3. Expand to matrices / systems when needed
