# Draft card: `narrow-catch`

Draft for plan item 10 (`../../crossroads-plan.md`), written on 2026-12-02 from the Python and C# re-run passes. Nothing here is in the live catalog. It is the catching half of the error group described in `../../crossroads-style-catalog.md`; the raising half is `typed-failures.md` in this directory.

- **Proposed smell:** `catch_all_handler`
- **Cue:** "a catch-all below the program's entry point that returns a default or carries on instead of rethrowing: in Python an except Exception or BaseException that logs the failure, in C# a catch (Exception), catch (SystemException) or bare catch"
- **Weight:** 3
- **Entry:** `narrow-catch`
- **Kind:** `idiom`
- **Languages:** `["python", "csharp"]`
- **Summary:** "A catch-all deep in the code treats bugs and outages like the one failure the author expected; catch only what the unit handles and leave the rest to one handler at the program's edge."

**Sources per language** (fetched and anchors checked on 2026-12-02 by the Python and C# passes; the C# links were fetched again for this card on the same day):

| Language | Guide | Section | Link |
|---|---|---|---|
| Python | Google Python Style Guide | 2.4 Exceptions: "Never use catch-all `except:` statements, or catch `Exception` or `StandardError`, unless you are re-raising the exception, or creating an isolation point in the program where exceptions are not propagated but are recorded and suppressed instead" | https://google.github.io/styleguide/pyguide.html#24-exceptions |
| Python | PEP 8 | Programming Recommendations: catch specific exceptions where possible (looser than Google: a broad handler that logs is accepted) | https://peps.python.org/pep-0008/#programming-recommendations |
| Python | ruff | `BLE001` blind-except, in the default set, exempts a handler that re-raises or logs with `exc_info` | https://docs.astral.sh/ruff/rules/blind-except/ |
| C# | Framework Design Guidelines (2nd ed. on Learn), Using Standard Exception Types | Exception and SystemException: "DO NOT catch System.Exception or System.SystemException in framework code, unless you intend to rethrow"; "AVOID catching System.Exception or System.SystemException, except in top-level exception handlers" | https://learn.microsoft.com/dotnet/standard/design-guidelines/using-standard-exception-types#exception-and-systemexception |
| C# | .NET C# coding conventions | Language guidelines: "Only catch exceptions that can be properly handled; avoid catching general exceptions" | https://learn.microsoft.com/dotnet/csharp/fundamentals/coding-style/coding-conventions#language-guidelines |
| C# | .NET Best practices for exceptions | Use try/catch/finally blocks: "When your code can't recover from an exception, don't catch that exception"; order catches most derived first | https://learn.microsoft.com/dotnet/standard/exceptions/best-practices-for-exceptions#use-trycatchfinally-blocks-to-recover-from-errors-or-release-resources |
| C# | .NET Best practices for exceptions | Catch cancellation and asynchronous exceptions | https://learn.microsoft.com/dotnet/standard/exceptions/best-practices-for-exceptions#catch-cancellation-and-asynchronous-exceptions |
| C# | CA1031 | "Do not catch general exception types": exists but is disabled by default and under `AnalysisMode=Recommended` | https://learn.microsoft.com/dotnet/fundamentals/code-analysis/quality-rules/ca1031 |

## The card

```markdown
# Catch what you handle, where you can handle it

**Fits when** a handler below the program's edge catches everything (`except Exception` or `except BaseException` that logs the failure in Python; `catch (Exception)`, `catch (SystemException)` or a bare `catch` in C#) and then returns a default, sets a flag or carries on, so callers cannot tell a real result from a swallowed bug or outage.

**Steps**
1. For each catch-all, list what the `try` body can throw that this unit can do something useful about (a timeout, a missing file, a conflict, a value that does not parse), and what it does for each.
2. If the list is empty, delete the handler and let the failure reach the caller. Clean-up that sat in the handler moves to `with` or `finally` in Python, `using` or `finally` in C#.
3. If the handler exists only to turn one named, expected failure from one call into a value, narrow it to that failure around that call. In C#, apply the Try pattern (`csharp-try-pattern`) instead, and stop here. In Python, an `except ValueError:` around the one parse that keeps the fallback is the idiom.
4. Otherwise replace the catch-all with one handler per listed type, most specific first, and keep the fallback only for those: `except (FileNotFoundError, TimeoutError):` in Python; `catch (IOException)` in C#, with a `when` filter on a typed property (`HttpRequestException.StatusCode`, `SqlException.Number`) where the type is too broad.
5. If the catch-all exists so that one failure does not stop the rest (one request, one message, one loop iteration, one thread), move it to the single place that owns that boundary: the request handler or middleware, the worker or hosted service's loop, the message handler's outer loop, the thread's outermost block, or `main`. Log there once, with the traceback, and fail that unit of work. If no such place has a handler, add one.
6. Check the unit's callers. Where they relied on `None` or a default meaning "something broke", have them handle the specific failures from step 4. Where a layer must add context, wrap and re-raise (`raise XError(...) from err`, `throw new XException("...", ex)`) or re-raise as is (`raise`, `throw;`). Do not log and re-raise at every level.

**Traps**
- The outermost block of a thread, task, request or job is the isolation point both guides allow, and so is a handler that re-raises. A catch-all there is not this smell.
- Callbacks from third-party or native code, plugin hosts and finalizers are sometimes isolation points by design. Say so in the proposal and in a comment, rather than removing the handler.
- Do not replace the catch-all with a long list of everything the code might throw. If the unit cannot name what it expects, it expects nothing and should not catch.
- Do not swallow cancellation or interrupts: `OperationCanceledException` in C#, `asyncio.CancelledError` and `KeyboardInterrupt` in Python, which `except BaseException` and a bare `except:` catch. `catch (Exception ex) when (ex is not OperationCanceledException)` deep in the code is still a catch-all.
- Do not narrow by reading the message (`if "timeout" in str(e)`, `when (ex.Message.Contains(...))`). If the only way to tell the expected failure apart is its text, that is `typed-failures`: give it a type in the producer first, then narrow to that type here.
- A fire-and-forget task whose failure nobody observes is `structured-concurrency`'s smell, not this one. Fix that first.

**Done when**
- No catch-all remains below the program's isolation points, except ones that re-raise.
- Each remaining handler names a type the unit handles, and does something specific to it.
- An unexpected failure reaches one handler at the edge, which logs it with its traceback intact.
```

## Merge notes

**What came from which draft.** The two drafts, Python's "Catch-all only at an isolation point" (`../python.md`, candidate 8) and C#'s "Catch what you handle, where you can handle it" (`../csharp.md`, candidate 1.5), describe the same fix in nearly the same order, so the merge was mostly a matter of choosing wording. The title is the C# draft's, because it says what to do rather than where the remaining catch-all may live, and it reads naturally in both languages. Step 1 and step 2 (empty list means delete; clean-up moves to `finally`) are the C# draft's steps 1 and 2, with Python's `with` added. Step 4 joins Python's step 2 with C#'s step 4, including the `when` filter on a typed property. Step 5, moving the catch-all to the boundary that owns one unit of work, merges Python's step 4 (request handler, worker or thread loop, `main`, and "add one there if it has none") with C#'s step 5 (middleware, hosted service loop, message handler loop, `Main`). Step 6 merges Python's step 5 (callers that relied on `None` meaning failure) with C#'s step 6 (wrap and rethrow, do not log and rethrow at every level). The traps take the isolation-point and re-raise exemptions from Python, the third-party callback and finalizer exemption from both, the "long tuple" trap from Python, and the cancellation, message-filter and `structured-concurrency` traps from C#. The done-when list merges both: the first line is Python's wording with C#'s "except ones that rethrow", the second is C#'s, and the third is both. The merged cue joins Python's catch-all spellings to C#'s cue, which was already language-neutral in its structure ("below the program's entry point that logs, returns a default or carries on instead of rethrowing").

**The hand-off to the Try pattern.** Step 3 is the C# draft's step 3, which hands a catch-all around one parse that returns a default to `csharp-try-pattern`, as `../../crossroads-style-catalog.md` asks. Python has no Try-pattern entry and the language's idiom runs the other way (asking forgiveness with a narrow `except` is normal Python), so the Python half of step 3 says what to do there instead: narrow the handler to the one exception around the one call and keep the fallback. I wrote that line; neither draft had it, because the Python draft predates the neutral merge. Because both `catch_all_handler` and `exception_as_control_flow` match a C# unit of that shape, the judge sees both entries, which the combined write-up records as intended.

**The boundary with `typed-failures`.** The two cards split the error group by where the fix lands: `typed-failures` changes the code that raises, so failures can be told apart without reading text, and this card changes the code that catches, so it stops catching what it cannot handle. The C# draft already forbade filtering on the message; I widened that trap to Python (`"timeout" in str(e)`) and made it point at `typed-failures` with an order, type first and then narrow, so a unit that shows both smells gets the same instruction from both cards. `typed-failures.md` has the matching trap.

**What is new.** Besides the Python line in step 3 and the cross-reference above, the cancellation trap gained a Python half. `asyncio.CancelledError` has derived from `BaseException` since Python 3.8, and `KeyboardInterrupt` always has, so `except BaseException` and a bare `except:` swallow both, while `except Exception` does not. This comes from the Python standard library's exception hierarchy, not from either style guide, and the Python draft did not mention it; it is there because the Fits-when names `BaseException` and bare `except:` and the C# half of the trap would otherwise have no Python counterpart. The C# source table adds Best practices' "Catch cancellation and asynchronous exceptions" section to support the C# half, which the C# draft asserted without a citation.

**What was dropped.** The C# draft's trap that `catch (Exception ex) when (ex is not OperationCanceledException)` "is right only at the top-level handler" was kept but folded into the cancellation trap, since both are about the same filter. The Python draft's note that plugin hosts are "sometimes isolation points by design" merged with the C# list of callbacks, native code and finalizers into one trap. Python's `raise ... from err` re-raise exemption moved from its own trap into the first trap and step 6. Nothing of substance was removed.

**Linter status, unchanged from the drafts.** In Python, ruff's default `E722` (bare `except`) and `BLE001` (blind `except Exception`) cover the handler that neither logs nor re-raises, but `BLE001` exempts a handler that logs with `exc_info`, such as `logger.exception(...)`, which is the case this card is for. In C#, CA1031 targets the smell directly but is disabled at the default and under `AnalysisMode=Recommended` in SDK 10.0.200.

**Decisions, 2026-12-02.** The cue is narrowed to the case no default linter flags. In Python that is a catch-all that logs the failure, which `BLE001` exempts; a bare `except:` and a silent `except Exception:` are left to ruff's `E722` and `BLE001`, as the linter filter for every entry requires. In C# all forms stay, because CA1031 is off by default and under Recommended. The kind is `idiom`, decided on 2026-12-02: in `lib/crossroads/config.py` the kind is only a required label and no code branches on it, while the scoping by language is done by `languages`, so a language-neutral entry is an idiom whose `languages` list has more than one language.

**Open questions.**
1. Settled above. The question was: the cue also matches a Python bare `except:` and a silent `except Exception:`, which ruff's defaults already flag. Should the cue exclude them (for example "that logs the error, then returns a default or carries on"), so the entry fires only on the log-and-suppress case the linter exempts? I kept the broader cue because the fix is the same and an observer cannot know whether the project runs ruff.
2. TypeScript and Go are not listed. TypeScript has no typed `catch`, so every `catch (e)` is a catch-all by construction, and the TypeScript pass folded the relevant advice into `focused-try`. Go has no exceptions; its nearest form is a `recover()` deep in a library, which `go-error-return` covers. Both omissions look right, but a reviewer should confirm that TypeScript's catch-and-return-default case is meant to land on `focused-try` and `railway-workflow`, not here.
3. As for the other C# candidates, the C# sources rest on the second-edition Framework Design Guidelines as published on Learn; whether the third edition changed the guidance on catching `Exception` has not been checked.
