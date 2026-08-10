# Compare random forest and gradient boosting on a synthetic regression task.
#
# Practice ml-003. Generates a nonlinear regression data set entirely
# in-script (n = 2000, 8 features, fixed seed), fits ranger and xgboost
# (xgb.train + xgb.DMatrix API) on the same train/validation split, and
# prints:
#
#   1. Validation RMSE across ensemble sizes for RF (near defaults) and
#      XGBoost at two learning rates -- RF is robust to its defaults while
#      boosting trades the learning rate off against the number of rounds.
#   2. XGBoost early stopping: the best iteration found on the validation set.
#   3. Top-3 feature importances from both models and how much they agree.
#
# Only features f1-f5 carry signal; f6-f8 are pure noise. Runs in a few
# seconds; no files are read or written.
#
# Run from any working directory:
#   Rscript practices/ml-003-forest-vs-xgboost/solutions/solution.R

suppressPackageStartupMessages({
  library(ranger)
  library(xgboost)
})

SEED <- 42L
N_ROWS <- 2000L
ENSEMBLE_SIZES <- c(25L, 50L, 100L, 200L, 400L)

#' Simulate a nonlinear regression task with 8 features.
#'
#' Only f1-f5 matter:
#'   y = 4*sin(1.5*f1) + 3*f2*f3 + 2*f4^2 - 1.5*f5 + eps,  eps ~ N(0, 1.5)
#' f6-f8 are irrelevant noise features. Features are Uniform(-2, 2).
#' Returns a data.frame with columns f1..f8 and y.
make_data <- function(n_rows = N_ROWS, seed = SEED) {
  set.seed(seed)
  X <- matrix(runif(n_rows * 8L, min = -2, max = 2), ncol = 8L)
  colnames(X) <- paste0("f", 1:8)
  signal <- 4 * sin(1.5 * X[, "f1"]) + 3 * X[, "f2"] * X[, "f3"] +
    2 * X[, "f4"]^2 - 1.5 * X[, "f5"]
  y <- signal + rnorm(n_rows, mean = 0, sd = 1.5)
  df <- as.data.frame(X)
  df$y <- y
  df
}

#' Random train/validation split. Returns list(train = ..., valid = ...).
split_data <- function(df, valid_frac = 0.2, seed = SEED) {
  set.seed(seed + 1L)
  n_valid <- floor(nrow(df) * valid_frac)
  valid_idx <- sample.int(nrow(df), n_valid)
  list(train = df[-valid_idx, , drop = FALSE],
       valid = df[valid_idx, , drop = FALSE])
}

#' Root mean squared error.
rmse <- function(y_true, y_pred) {
  sqrt(mean((y_true - y_pred)^2))
}

#' Feature matrix (drop the outcome column) for xgb.DMatrix.
feature_matrix <- function(df) {
  as.matrix(df[, setdiff(names(df), "y"), drop = FALSE])
}

#' Validation RMSE of a ranger forest with `num_trees` trees, near defaults.
rf_validation_rmse <- function(train_df, valid_df, num_trees) {
  fit <- ranger(y ~ ., data = train_df, num.trees = num_trees,
                seed = SEED, num.threads = 2L)
  pred <- predict(fit, data = valid_df)$predictions
  rmse(valid_df$y, pred)
}

#' Validation RMSE of xgboost with a fixed number of rounds and eta.
xgb_validation_rmse <- function(train_df, valid_df, nrounds, eta) {
  dtrain <- xgb.DMatrix(feature_matrix(train_df), label = train_df$y)
  fit <- xgb.train(
    params = list(objective = "reg:squarederror", eta = eta,
                  max_depth = 3L, seed = SEED, nthread = 2L),
    data = dtrain, nrounds = nrounds, verbose = 0)
  pred <- predict(fit, xgb.DMatrix(feature_matrix(valid_df)))
  rmse(valid_df$y, pred)
}

#' Validation RMSE for RF and XGBoost (two learning rates) per ensemble size.
validation_curve_table <- function(train_df, valid_df, sizes = ENSEMBLE_SIZES) {
  data.frame(
    n_estimators = sizes,
    rf_default = vapply(sizes, function(s)
      rf_validation_rmse(train_df, valid_df, s), numeric(1)),
    xgb_eta_030 = vapply(sizes, function(s)
      xgb_validation_rmse(train_df, valid_df, s, 0.30), numeric(1)),
    xgb_eta_005 = vapply(sizes, function(s)
      xgb_validation_rmse(train_df, valid_df, s, 0.05), numeric(1))
  )
}

#' Fit xgboost with early stopping monitored on the validation set.
#'
#' Returns list(model, best_iteration, valid_rmse). After early stopping,
#' predict() automatically uses the best iteration.
fit_xgb_early_stopping <- function(train_df, valid_df, eta = 0.15,
                                   max_rounds = 500L, patience = 30L) {
  dtrain <- xgb.DMatrix(feature_matrix(train_df), label = train_df$y)
  dvalid <- xgb.DMatrix(feature_matrix(valid_df), label = valid_df$y)
  fit <- xgb.train(
    params = list(objective = "reg:squarederror", eta = eta,
                  max_depth = 3L, seed = SEED, nthread = 2L),
    data = dtrain, nrounds = max_rounds,
    evals = list(valid = dvalid),
    early_stopping_rounds = patience, verbose = 0)
  best_iter <- as.integer(xgb.attr(fit, "best_iteration"))
  pred <- predict(fit, dvalid)
  list(model = fit, best_iteration = best_iter,
       valid_rmse = rmse(valid_df$y, pred))
}

#' Names of the k largest values in a named numeric vector, descending.
top_features <- function(named_importance, k = 3L) {
  names(sort(named_importance, decreasing = TRUE))[seq_len(min(k, length(named_importance)))]
}

#' How many features the two top-k importance lists share (0..k).
importance_overlap <- function(imp_a, imp_b, k = 3L) {
  length(intersect(top_features(imp_a, k), top_features(imp_b, k)))
}

#' Run the full comparison and print the results.
main <- function() {
  df <- make_data()
  parts <- split_data(df)
  train_df <- parts$train
  valid_df <- parts$valid
  baseline <- rmse(valid_df$y, rep(mean(train_df$y), nrow(valid_df)))

  cat("=== ml-003: Random forest vs gradient boosting (synthetic regression) ===\n")
  cat(sprintf("Data: n=%d, 8 features (f1-f5 informative, f6-f8 noise), seed=%d\n",
              nrow(df), SEED))
  cat(sprintf("Split: %d train / %d validation\n", nrow(train_df), nrow(valid_df)))
  cat(sprintf("Baseline RMSE (predict the training mean): %.3f\n", baseline))

  cat("\n-- Validation RMSE vs ensemble size --\n")
  curve <- validation_curve_table(train_df, valid_df)
  print(format(curve, digits = 4), row.names = FALSE)

  rf_spread <- max(curve$rf_default) - min(curve$rf_default)
  cat(sprintf("\nRF spread across sizes (max - min RMSE): %.3f", rf_spread))
  cat("  -> defaults are already close to optimal\n")

  es <- fit_xgb_early_stopping(train_df, valid_df)
  cat("\n-- XGBoost early stopping (eta=0.15, max 500 rounds, patience 30) --\n")
  cat(sprintf("Best iteration: %d    Validation RMSE: %.3f\n",
              es$best_iteration, es$valid_rmse))

  rf_final <- ranger(y ~ ., data = train_df, num.trees = 200L,
                     importance = "impurity", seed = SEED, num.threads = 2L)
  rf_imp <- rf_final$variable.importance
  xgb_imp_table <- xgb.importance(model = es$model)
  xgb_imp <- setNames(xgb_imp_table$Gain, xgb_imp_table$Feature)
  overlap <- importance_overlap(rf_imp, xgb_imp, k = 3L)

  cat("\n-- Feature importances (top 3) --\n")
  cat(sprintf("RF  (impurity): %s\n", paste(top_features(rf_imp), collapse = ", ")))
  cat(sprintf("XGB (gain):     %s\n", paste(top_features(xgb_imp), collapse = ", ")))
  cat(sprintf("Top-3 overlap: %d of 3\n", overlap))

  noise_names <- c("f6", "f7", "f8")
  noise_share_rf <- sum(rf_imp[noise_names]) / sum(rf_imp)
  noise_share_xgb <- sum(xgb_imp[intersect(noise_names, names(xgb_imp))])
  cat(sprintf("Importance mass on the pure-noise features f6-f8: RF=%.3f, XGB=%.3f\n",
              noise_share_rf, noise_share_xgb))

  cat("\n-- Takeaways --\n")
  cat("RF: averaging deep, decorrelated trees; more trees never hurt accuracy,\n")
  cat("    so the defaults are a strong baseline out of the box.\n")
  cat("XGB: sequential residual fitting; learning rate and rounds interact,\n")
  cat("    so tune them together or let early stopping pick the rounds.\n")
  invisible(NULL)
}

if (identical(Sys.getenv("CPL_SOLUTION_AUTORUN", "1"), "1")) main()
