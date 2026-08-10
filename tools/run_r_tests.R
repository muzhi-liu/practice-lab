# Run every practice's testthat suite from the repository root.
#
# Usage:  Rscript tools/run_r_tests.R
#
# Discovers practices/*/tests/test_*.R and runs each with testthat, reporting
# a per-file pass/fail summary. Exits non-zero on any failure so check_all.py
# and CI can detect problems.

if (!requireNamespace("testthat", quietly = TRUE)) {
  stop("The 'testthat' package is required. One-time install:\n",
       "  install.packages('testthat')", call. = FALSE)
}

# Repo root = parent of the directory containing this script.
args_all <- commandArgs(trailingOnly = FALSE)
script_path <- sub("^--file=", "", grep("^--file=", args_all, value = TRUE))
repo_root <- normalizePath(file.path(dirname(script_path), ".."))

test_files <- Sys.glob(file.path(repo_root, "practices", "*", "tests", "test_*.R"))
if (length(test_files) == 0) {
  cat("No R test files found under practices/*/tests/ - nothing to run.\n")
  quit(status = 0)
}

failures <- 0L
for (tf in test_files) {
  cat("\n==", tf, "==\n")
  result <- tryCatch(
    {
      res <- testthat::test_file(tf, reporter = "summary")
      df <- as.data.frame(res)
      sum(df$failed) + sum(df$error)
    },
    error = function(e) {
      cat("ERROR while running", tf, ":", conditionMessage(e), "\n")
      1L
    }
  )
  failures <- failures + result
}

if (failures > 0) {
  cat(sprintf("\n%d R test failure(s).\n", failures))
  quit(status = 1)
}
cat("\nAll R tests passed.\n")
quit(status = 0)
