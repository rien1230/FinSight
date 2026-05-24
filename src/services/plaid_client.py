# src/services/plaid_client.py
import pandas as pd
import numpy as np
from datetime import datetime, timedelta


class PlatinumPlaid:
    """
    Demo data generator that mimics Plaid transactions.
    Change the 'days' argument to get a different slice so
    your KPIs (volume/fraud alerts/coverage) update.
    Swap this out for real Plaid once ready.
    """
    MERCHANTS = [
        "Amazon", "Tesco", "Sainsbury's", "Apple", "ASOS",
        "Uber", "Shell", "Netflix", "Pret A Manger", "Ikea",
        "Deliveroo", "Trainline", "Booking.com", "HMV", "Boots",
        "Currys", "B&Q", "Costa", "Greggs", "JustEat"
    ]
    PREMIUM = {"Apple", "Ikea", "Booking.com", "Amazon"}

    def get_transactions(self, days: int = 90) -> pd.DataFrame:
        # Seed by 'days' so the slider changes the sample deterministically
        rng = np.random.default_rng(seed=days)
        n = int(2.5 * days)  # ~2.5 tx/day

        end = datetime.now()
        start = end - timedelta(days=days)
        dates = pd.to_datetime(rng.integers(start.timestamp(), end.timestamp(), n), unit="s")

        names = rng.choice(self.MERCHANTS, size=n)
        base = rng.normal(loc=65, scale=35, size=n).clip(1, None)
        # add some outliers to give the anomaly model something to find
        spikes_idx = rng.choice(n, size=max(3, n // 20), replace=False)
        base[spikes_idx] *= rng.uniform(4, 12, size=spikes_idx.size)

        df = pd.DataFrame({
            "date": dates,
            "name": names,
            "amount": base.round(2),
        })
        df["merchant_tier"] = np.where(df["name"].isin(self.PREMIUM), "Premium", "Standard")
        return df.sort_values("date").reset_index(drop=True)
