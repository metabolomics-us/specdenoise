# SpecDenoise code review and local verification

Target is the existing metabolomics-us/specdenoise worktree at work-session. Project Hoffman is the scientific reference, and Impossible Mass Denoise is the MCP transport reference.

| ID | Criterion | Verification | Status |
|---|---|---|---|
| A1 | Denoising uses real Project Hoffman and preserves its fragment decisions | Direct upstream parity and known-answer fixture through REST and MCP | Passed. REST and MCP match Hoffman on the glucose fixture with two retained peaks and one rejected. |
| A2 | REST serves single and batch requests and rejects invalid input | Black-box HTTP tests | Passed. Single and batch HTTP calls, reason codes, and invalid input exercised. |
| A3 | MCP initializes, lists tools, and serves calls on Streamable HTTP | Real MCP client over HTTP | Passed. Streamable HTTP initialization, tool discovery and all three tools. Stdio initialization and capabilities also passed. |
| A4 | Website routes and form operate with the backend | Browser crawl and functional check | Passed. Five routes crawled without errors. Desktop and phone known-answer and invalid-input flows passed. |
| D1 | Python and operations scripts parse | compileall and bash syntax checks | Passed Python compilation, Bash syntax, JavaScript syntax, and git diff --check |
| D2 | All local tests pass | pytest | Passed. 15 pytest tests. |
| D3 | CI passes after pushing | Applicable if pushed | Unpushed |

Use real dependencies and source-defined interfaces. Scan for stubs and preserve test expectations. Release and catalog registration use the existing deployment paths.

## Release and comparison

| ID | Criterion | Verification | Status |
|---|---|---|---|
| R1 | SpecDenoise MCP tools answer on Streamable HTTP | Call every advertised tool on the candidate and release endpoints | Open |
| R2 | Compare the two denoisers on identical inputs | Record raw calls and plot per-peak agreement and disagreements | Open |
| R3 | Deploy the reviewed revision | Merged PR, CI, external health and protocol probes | Open |
| R4 | Register SpecDenoise in the WCMC catalog | Manifest validation, conformance, and published portal check | Open |
