import os
import joblib
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score, precision_score, recall_score, f1_score,
    confusion_matrix, classification_report
)
from features import load_pr_features, engineer_features

MODEL_OUTPUT_DIR = "models"
os.makedirs(MODEL_OUTPUT_DIR, exist_ok=True)


def main():
    print("Loading data from warehouse...")
    df = load_pr_features()
    df, feature_cols = engineer_features(df)

    X = df[feature_cols]
    y = df["merged_fast"]

    print(f"\nDataset: {len(df)} PRs, {len(feature_cols)} features")
    print(f"Class balance: {y.value_counts(normalize=True).round(3).to_dict()}")

    # Split into train/test - stratify keeps the same class balance in both sets
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )
    print(f"\nTrain set: {len(X_train)} rows | Test set: {len(X_test)} rows")

    # Random Forest: a solid, defensible default for tabular data like this -
    # handles non-linear relationships and mixed feature types well, and
    # gives us feature importance for free, which is great for explaining
    # the model's behavior in an interview.
    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=10,
        min_samples_leaf=5,
        class_weight="balanced",  # compensates for the 67/33 imbalance
        random_state=42,
        n_jobs=-1,
    )

    print("\nTraining model...")
    model.fit(X_train, y_train)

    # Evaluate
    y_pred = model.predict(X_test)

    print("\n" + "=" * 50)
    print("MODEL EVALUATION")
    print("=" * 50)
    print(f"Accuracy:  {accuracy_score(y_test, y_pred):.3f}")
    print(f"Precision: {precision_score(y_test, y_pred):.3f}")
    print(f"Recall:    {recall_score(y_test, y_pred):.3f}")
    print(f"F1 Score:  {f1_score(y_test, y_pred):.3f}")

    print("\nConfusion Matrix:")
    print(confusion_matrix(y_test, y_pred))

    print("\nFull Classification Report:")
    print(classification_report(y_test, y_pred, target_names=["Not Fast", "Merged Fast"]))

    print("\nFeature Importances:")
    importances = pd.Series(model.feature_importances_, index=feature_cols).sort_values(ascending=False)
    print(importances)

    # Save the trained model to disk for later use (e.g., a dashboard)
    model_path = os.path.join(MODEL_OUTPUT_DIR, "pr_risk_model.joblib")
    joblib.dump({"model": model, "feature_cols": feature_cols}, model_path)
    print(f"\nModel saved to {model_path}")


if __name__ == "__main__":
    main()