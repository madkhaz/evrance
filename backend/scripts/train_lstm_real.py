"""
LSTM demand forecaster, retrained on REAL session-derived demand
(lstm_dataset_real.npz). Now a regression task (predict normalized
demand level 0-1 for next hour) rather than binary occupied/free,
since the real signal is a continuous active-session count.
"""
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset
from sklearn.metrics import mean_absolute_error, r2_score

torch.manual_seed(42)
np.random.seed(42)
DEVICE = torch.device("cuda" if torch.cuda.is_available() else "cpu")


class DemandLSTM(nn.Module):
    def __init__(self, n_features, hidden_size=32, num_layers=1, dropout=0.2):
        super().__init__()
        self.lstm = nn.LSTM(n_features, hidden_size, num_layers, batch_first=True,
                             dropout=dropout if num_layers > 1 else 0.0)
        self.head = nn.Sequential(
            nn.Linear(hidden_size, 32), nn.ReLU(), nn.Dropout(dropout), nn.Linear(32, 1)
        )

    def forward(self, x):
        out, _ = self.lstm(x)
        return self.head(out[:, -1, :]).squeeze(-1)


def main():
    d = np.load('/home/claude/fyp595_ai/lstm_dataset_real.npz', allow_pickle=True)
    X_train, y_train, X_test, y_test = d['X_train'], d['y_train'], d['X_test'], d['y_test']
    n_features = X_train.shape[-1]
    print(f"train={X_train.shape}, test={X_test.shape}")

    train_dl = DataLoader(TensorDataset(torch.tensor(X_train), torch.tensor(y_train)),
                           batch_size=128, shuffle=True)
    test_dl = DataLoader(TensorDataset(torch.tensor(X_test), torch.tensor(y_test)),
                          batch_size=256, shuffle=False)

    model = DemandLSTM(n_features).to(DEVICE)
    optim = torch.optim.Adam(model.parameters(), lr=1e-3)
    criterion = nn.MSELoss()

    for epoch in range(1, 7):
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

        model.eval()
        preds, trues = [], []
        with torch.no_grad():
            for xb, yb in test_dl:
                xb = xb.to(DEVICE)
                preds.extend(model(xb).cpu().numpy())
                trues.extend(yb.numpy())
        mae = mean_absolute_error(trues, preds)
        r2 = r2_score(trues, preds)
        print(f"Epoch {epoch} | train_loss={np.mean(tr_losses):.4f} | test MAE={mae:.4f} R2={r2:.4f}")

    # naive baseline: same hour last week (first timestep of window = demand_norm 168h ago)
    naive_pred = X_test[:, 0, 0]
    naive_mae = mean_absolute_error(y_test, naive_pred)
    naive_r2 = r2_score(y_test, naive_pred)
    print(f"\nNaive 'same hour last week' baseline -> MAE={naive_mae:.4f} R2={naive_r2:.4f}")

    torch.save({'model_state_dict': model.state_dict(), 'n_features': n_features},
               '/home/claude/fyp595_ai/demand_lstm_real.pt')
    print("Saved demand_lstm_real.pt")


if __name__ == "__main__":
    main()
