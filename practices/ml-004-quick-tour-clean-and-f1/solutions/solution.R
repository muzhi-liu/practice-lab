# Practice ml-004 - Quick tour: clean two columns and calculate F1.
#
# Synthetic customer demo. A small table arrives with two messy columns:
# is_returning holds inconsistent Boolean strings ("True", "true", "FALSE",
# "False", plus a few stray "yes" entries that must become missing) and spend
# holds numbers as text, including one "$"-prefixed value and one literal
# "N/A". The script:
#   1. generates seeded synthetic messy data in memory (no files, no downloads),
#   2. cleans both columns and drops the rows left with missing values,
#   3. makes a seeded stratified 70/30 train/validation split on churned,
#   4. fits a logistic regression (glm, binomial) and predicts at 0.5,
#   5. computes precision, recall, and F1 by hand from TP/FP/FN/TN.
#
# Run from any working directory:
#   Rscript solution.R
#
# Tests source this file with CPL_SOLUTION_AUTORUN=0 so main() does not fire.

if (!requireNamespace("dplyr", quietly = TRUE)) {
  stop("The 'dplyr' package is required. One-time install: install.packages('dplyr')",
       call. = FALSE)
}

#' Generate the seeded messy customer table.
#'
#' Columns:
#'   customer_id  - "C001" ... (chr)
#'   is_returning - "True"/"true"/"FALSE"/"False" plus a few "yes" (chr)
#'   spend        - numbers as text; one "$"-prefixed, one "N/A" (chr)
#'   churned      - binary label, depends on spend and is_returning (int)
#'
#' @param n integer, number of rows (default 300)
#' @param seed integer RNG seed (default 7)
#' @return data.frame with the four columns above
make_messy_data <- function(n = 300L, seed = 7L) {
  set.seed(seed)
  spend_num <- round(rgamma(n, shape = 4, scale = 25), 2)
  is_returning <- runif(n) < 0.45
  logit <- -2.8 + 0.018 * spend_num + 1.0 * is_returning
  churned <- as.integer(runif(n) < 1 / (1 + exp(-logit)))

  bool_str <- ifelse(is_returning,
                     sample(c("True", "true"), n, replace = TRUE),
                     sample(c("FALSE", "False"), n, replace = TRUE))
  yes_idx <- sample.int(n, 6L)
  bool_str[yes_idx] <- "yes"

  spend_str <- sprintf("%.2f", spend_num)
  special <- sample.int(n, 2L)
  spend_str[special[1]] <- paste0("$", spend_str[special[1]])
  spend_str[special[2]] <- "N/A"

  data.frame(
    customer_id = sprintf("C%03d", seq_len(n)),
    is_returning = bool_str,
    spend = spend_str,
    churned = churned
  )
}

#' Map inconsistent Boolean strings to logical.
#'
#' "True"/"true" (any case) -> TRUE, "FALSE"/"False" (any case) -> FALSE,
#' anything else (e.g. "yes") -> NA. Ambiguous tokens must NOT be guessed
#' into TRUE.
clean_boolean <- function(x) {
  low <- tolower(trimws(x))
  out <- rep(NA, length(x))
  out[low == "true"] <- TRUE
  out[low == "false"] <- FALSE
  out
}

#' Parse the text spend column to numeric.
#'
#' Strips a leading "$" and turns the literal "N/A" into NA before the
#' numeric conversion, so as.numeric() never warns about coercion.
clean_spend <- function(x) {
  s <- trimws(x)
  s[s == "N/A"] <- NA
  as.numeric(sub("^\\$", "", s))
}

#' Clean both columns and drop rows with missing values.
#'
#' @return list(clean = data.frame with is_returning as 0/1 integer,
#'   n_dropped = integer count of removed rows)
clean_table <- function(df) {
  out <- df
  out$is_returning <- clean_boolean(out$is_returning)
  out$spend <- clean_spend(out$spend)
  kept <- dplyr::filter(out, !is.na(is_returning), !is.na(spend))
  kept$is_returning <- as.integer(kept$is_returning)
  rownames(kept) <- NULL
  list(clean = kept, n_dropped = nrow(df) - nrow(kept))
}

#' Seeded stratified split: shuffle within each class, take 70% to train.
#'
#' Stratifying keeps the positive share (roughly) equal in both parts, so
#' threshold-based metrics on the validation set are not distorted by an
#' unlucky class imbalance draw.
#'
#' @return list(train = data.frame, valid = data.frame)
stratified_split <- function(df, label_col = "churned",
                             train_frac = 0.7, seed = 7L) {
  set.seed(seed)
  train_idx <- integer(0)
  for (lvl in sort(unique(df[[label_col]]))) {
    rows <- which(df[[label_col]] == lvl)
    n_train <- round(train_frac * length(rows))
    train_idx <- c(train_idx, sample(rows, n_train))
  }
  train_idx <- sort(train_idx)
  list(
    train = df[train_idx, , drop = FALSE],
    valid = df[-train_idx, , drop = FALSE]
  )
}

#' Fit logistic regression on train, return 0/1 predictions for valid.
fit_and_predict <- function(train, valid, threshold = 0.5) {
  model <- glm(churned ~ spend + is_returning, data = train,
               family = binomial())
  proba <- predict(model, newdata = valid, type = "response")
  as.integer(proba >= threshold)
}

#' The four cells of the 2x2 confusion table.
confusion_counts <- function(y_true, y_pred) {
  list(
    tp = sum(y_pred == 1 & y_true == 1),
    fp = sum(y_pred == 1 & y_true == 0),
    fn = sum(y_pred == 0 & y_true == 1),
    tn = sum(y_pred == 0 & y_true == 0)
  )
}

#' Precision, recall, and F1 from the confusion counts, by hand.
#'
#' Zero denominators return 0 rather than NaN - the convention used when a
#' classifier predicts no positives at all.
precision_recall_f1 <- function(tp, fp, fn) {
  precision <- if (tp + fp > 0) tp / (tp + fp) else 0
  recall <- if (tp + fn > 0) tp / (tp + fn) else 0
  f1 <- if (precision + recall > 0) {
    2 * precision * recall / (precision + recall)
  } else {
    0
  }
  list(precision = precision, recall = recall, f1 = f1)
}

#' Run the full demo, print the key numbers, and return them invisibly.
main <- function() {
  raw <- make_messy_data()
  cleaned <- clean_table(raw)
  clean <- cleaned$clean

  split <- stratified_split(clean)
  train <- split$train
  valid <- split$valid
  train_pos <- mean(train$churned)
  valid_pos <- mean(valid$churned)

  y_pred <- fit_and_predict(train, valid)
  counts <- confusion_counts(valid$churned, y_pred)
  metrics <- precision_recall_f1(counts$tp, counts$fp, counts$fn)

  cat("ml-004  Quick tour: clean two columns and calculate F1 (R)\n")
  cat(strrep("-", 55), "\n", sep = "")
  cat(sprintf("raw rows:                 %d\n", nrow(raw)))
  cat(sprintf("rows dropped in cleaning: %d (unmappable Boolean or missing spend)\n",
              cleaned$n_dropped))
  cat(sprintf("clean rows:               %d\n", nrow(clean)))
  cat("\nStratified 70/30 split (seeded):\n")
  cat(sprintf("  train rows:             %d (positive share %.3f)\n",
              nrow(train), train_pos))
  cat(sprintf("  valid rows:             %d (positive share %.3f)\n",
              nrow(valid), valid_pos))
  cat("\nLogistic regression (glm), threshold 0.5, validation set:\n")
  cat(sprintf("  TP=%d  FP=%d  FN=%d  TN=%d\n",
              counts$tp, counts$fp, counts$fn, counts$tn))
  cat(sprintf("  precision:              %.4f\n", metrics$precision))
  cat(sprintf("  recall:                 %.4f\n", metrics$recall))
  cat(sprintf("  F1:                     %.4f\n", metrics$f1))

  invisible(list(
    n_raw = nrow(raw),
    n_dropped = cleaned$n_dropped,
    n_clean = nrow(clean),
    n_train = nrow(train),
    n_valid = nrow(valid),
    train_pos_share = train_pos,
    valid_pos_share = valid_pos,
    tp = counts$tp, fp = counts$fp, fn = counts$fn, tn = counts$tn,
    precision = metrics$precision,
    recall = metrics$recall,
    f1 = metrics$f1
  ))
}

if (identical(Sys.getenv("CPL_SOLUTION_AUTORUN", "1"), "1")) main()
