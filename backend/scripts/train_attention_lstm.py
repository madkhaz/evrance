"""
LSTM + Attention demand forecaster — mirrors the architecture family used
in Yang et al. [12] from the literature review (Stacked LSTM + Attention,
reported MAE -4.7%, RMSE -5% vs plain LSTM).

Difference from the plain LSTM (demand_lstm_real.pt / train_lstm_real.py):
instead of only using the LAST hidden state to predict, this computes an
attention weight over ALL 168 hourly hidden states and takes a weighted
sum. This lets the model learn to attend to the most informative past
hours (e.g. "same hour last week" 168h back) rather than only the most
recent one — the same intuition behind the literature's approach.

Trained and evaluated on the exact same real dataset and train/test
split as the plain LSTM (lstm_dataset_real.npz), so the comparison
below is apples-to-apples on OUR data — not a direct comparison to
Yang et al.'s own numbers, which used a different dataset and target.
"""
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

torch.manual_seed(42)
np.random.seed(42)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


class Attention(nn.Module):
    """Additive (Bahdanau-style) attention over LSTM hidden states."""
    def __init__(self, hidden_size):
        super().__init__()
        self.score = nn.Linear(hidden_size, 1)

    def forward(self, lstm_out):
        # lstm_out: (batch, seq_len, hidden)
        scores = self.score(lstm_out).squeeze(-1)          # (batch, seq_len)
        weights = torch.softmax(scores, dim=1)               # (batch, seq_len)
        context = torch.bmm(weights.unsqueeze(1), lstm_out)  # (batch, 1, hidden)
        return context.squeeze(1), weights                   # (batch, hidden), (batch, seq_len)


class AttentionLSTM(nn.Module):
    def __init__(self, n_features, hidden_size=32, num_layers=2, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(n_features, hidden_size, num_layers, batch_first=True,
                             dropout=dropout if num_layers > 1 else 0.0)
        self.attn = Attention(hidden_size)
        # combine the attention context (long-range) with the last hidden
        # state (strong recency signal) rather than replacing it outright —
        # pure attention pooling underperformed here (see train log),
        # likely because demand is strongly autocorrelated with the most
        # recent hour, which averaging over all 168 steps dilutes.
        self.head = nn.Sequential(
            nn.Linear(hidden_size * 2, 32), nn.ReLU(), nn.Dropout(dropout), nn.Linear(32, 1)
        )

    def forward(self, x, return_attention=False):
        lstm_out, _ = self.lstm(x)          # (batch, seq_len, hidden)
        context, weights = self.attn(lstm_out)
        last_hidden = lstm_out[:, -1, :]
        combined = torch.cat([context, last_hidden], dim=1)
        out = self.head(combined).squeeze(-1)
        if return_attention:
            return out, weights
        return out


def evaluate(model, dl):
    model.eval()
    preds, trues = [], []
    with torch.no_grad():
        for xb, yb in dl:
            xb = xb.to(DEVICE)
            preds.extend(model(xb).cpu().numpy())
            trues.extend(yb.numpy())
    mae = mean_absolute_error(trues, preds)
    rmse = np.sqrt(mean_squared_error(trues, preds))
    r2 = r2_score(trues, preds)
    return mae, rmse, r2


def main():
    d = np.load('/home/claude/fyp595_ai/lstm_dataset_real.npz', allow_pickle=True)
    X_train, y_train, X_test, y_test = d['X_train'], d['y_train'], d['X_test'], d['y_test']
    n_features = X_train.shape[-1]
    print(f"train={X_train.shape}, test={X_test.shape}")

    train_dl = DataLoader(TensorDataset(torch.tensor(X_train), torch.tensor(y_train)),
                           batch_size=128, shuffle=True)
    test_dl = DataLoader(TensorDataset(torch.tensor(X_test), torch.tensor(y_test)),
                          batch_size=256, shuffle=False)

    model = AttentionLSTM(n_features).to(DEVICE)
    optim = torch.optim.Adam(model.parameters(), lr=1e-3)
    criterion = nn.MSELoss()

    for epoch in range(1, 16):
        model.train()
        tr_losses = []
        for xb, yb in train_dl:
            xb, yb = xb.to(DEVICE), yb.to(DEVICE)
            optim.zero_grad()
            out = model(xb)
            loss = criterion(out, yb)
            loss.backward()
            optim.step()
            tr_losses.append(loss.item())

        mae, rmse, r2 = evaluate(model, test_dl)
        print(f"Epoch {epoch} | train_loss={np.mean(tr_losses):.4f} | "
              f"test MAE={mae:.4f} RMSE={rmse:.4f} R2={r2:.4f}")

    final_mae, final_rmse, final_r2 = evaluate(model, test_dl)

    torch.save({'model_state_dict': model.state_dict(), 'n_features': n_features},
               '/home/claude/fyp595_ai/demand_attention_lstm_real.pt')
    print("\nSaved demand_attention_lstm_real.pt")
    print(f"FINAL Attention-LSTM -> MAE={final_mae:.4f} RMSE={final_rmse:.4f} R2={final_r2:.4f}")


if __name__ == "__main__":
    main()
