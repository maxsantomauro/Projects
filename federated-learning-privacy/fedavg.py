"""Part A: federated averaging. Your group writes the four functions below.

The server never sees a record. Each round it sends the current model to the
phones, each phone trains that model on its own records (model.local_train),
and the server averages the models that come back. README.md walks through
one round by hand before you write any code.

Python reference: https://docs.python.org/3/library/random.html
"""

import random

import model  # noqa: F401  (run_fedavg and train_centralized call model)


def weighted_average(updates):
    """Average several models, weighting each by how many records trained it.

    `updates` is a list of (w, b, n): a model's weights, its bias, and the
    number of records the phone trained it on. A phone with 80 records counts
    twice as much as a phone with 40. Return (w, b).
    """
    # 1. Total number of records across all the updates.
    total = sum(n for _w, _b, n in updates)
    # 2. For each weight position j, the record-weighted average of w[j].
    d = len(updates[0][0])
    w = [sum(uw[j] * n for uw, _b, n in updates) / total for j in range(d)]
    # 3. The same for the bias.
    b = sum(ub * n for _w, ub, n in updates) / total
    # 4. Return the averaged model.
    return w, b



def sample_clients(n_clients, fraction, rng):
    """Pick which phones take part this round. Real systems never reach every phone.

    Return a sorted list of round(fraction * n_clients) different phone
    numbers from 0 to n_clients - 1, and never fewer than one. Use `rng`
    (a random.Random) so a run can be repeated exactly.
    """
    # 1. How many phones: fraction of all phones, rounded, at least 1.
    k = max(1, round(fraction * n_clients))
    # 2. k different phone numbers, chosen by rng (no repeats).
    picked = rng.sample(range(n_clients), k)
    # 3. Sorted, so the order is predictable.
    return sorted(picked)


def run_fedavg(clients, rounds=20, local_epochs=5, lr=0.5, fraction=1.0, seed=0, test=None):
    """Train one model across the phones without collecting their records.

    `clients` is a list with one list of records per phone. Start from
    model.zeros, then for each round: pick phones with sample_clients, let each
    picked phone run model.local_train on its own records starting from the
    current model (batch size 8), and replace the current model with the
    weighted average of what they return.

    Return (w, b, history). When `test` is given, history holds the test
    accuracy (model.accuracy) after each round; otherwise it is an empty list.
    """
    rng = random.Random(seed)
    # 1. The server's starting model: all zeros, one weight per feature.
    d = len(clients[0][0][0])
    w, b = model.zeros(d)
    # 2. Empty history.
    history = []
    # 3. The rounds.
    for _ in range(rounds):
        # a. Pick this round's phones.
        picked = sample_clients(len(clients), fraction, rng)
        # b. Each picked phone trains a copy of the current model on its own records.
        updates = []
        for i in picked:
            new_w, new_b = model.local_train(w, b, clients[i], lr, local_epochs, 8, rng)
            updates.append((new_w, new_b, len(clients[i])))
        # c. The server replaces its model with the weighted average.
        w, b = weighted_average(updates)
        # d. Record test accuracy if a test set was given.
        if test is not None:
            history.append(model.accuracy(w, b, test))
    # 4. Return the final model and the history.
    return w, b, history



def train_centralized(clients, epochs=20, lr=0.5, seed=0):
    """The baseline federated learning gives up: the server holds every record.

    Pool every phone's records into one list and train one model on it with
    model.local_train (batch size 8). Return (w, b).
    """
    # 1. Pool every phone's records into one list.
    pooled = [record for phone in clients for record in phone]
    # 2. Start from an all-zero model.
    w, b = model.zeros(len(pooled[0][0]))
    # 3. Train once on everything.
    return model.local_train(w, b, pooled, lr, epochs, 8, random.Random(seed))
