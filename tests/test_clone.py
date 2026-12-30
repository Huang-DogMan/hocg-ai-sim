"""存檔與還原：手寫的複製必須和 deepcopy 一樣完整，而且不能和原本的場面共用會變的物件。"""

import copy
import unittest

import helpers  # noqa: F401

from holotcg.ai import RandomAI
from holotcg.engine import apply, legal_actions, new_game
from holotcg.play import deck
from holotcg.state import Action

SHARED_OK = {"card_number", "owner"}  # 開局後不會再變


def mutable_ids(obj, path="", out=None, seen=None):
    """收集物件裡所有會變的東西（list、dict、有 __dict__ 的物件）的 id。"""
    if out is None:
        out, seen = {}, set()
    if id(obj) in seen:
        return out
    if isinstance(obj, (list, dict)) or (hasattr(obj, "__dict__") and not isinstance(obj, (Action, type))):
        seen.add(id(obj))
        out[id(obj)] = path
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "ops":  # 效果定義（EFFECTS 裡的唯讀資料），引擎不會修改
                continue
            mutable_ids(v, f"{path}[{k!r}]", out, seen)
    elif isinstance(obj, (list, tuple)):
        for i, v in enumerate(obj):
            mutable_ids(v, f"{path}[{i}]", out, seen)
    elif hasattr(obj, "__dict__") and not isinstance(obj, (Action, type)):
        for k, v in vars(obj).items():
            if path == "" and k in SHARED_OK or k == "rng":
                continue
            mutable_ids(v, f"{path}.{k}", out, seen)
    return out


class TestClone(unittest.TestCase):
    def test_clone_matches_deepcopy_and_shares_nothing(self):
        for seed in range(3):
            state = new_game(deck("justice", seed % 2), deck("advent"), seed)
            r = RandomAI(seed)
            step = 0
            while not state.over:
                c = state.copy()
                ref = copy.deepcopy(state)
                if step % 7 == 0:
                    shared = set(mutable_ids(state)) & set(mutable_ids(c))
                    self.assertEqual(shared, set(), [mutable_ids(state)[i] for i in shared][:5])
                a = r.rng.choice(legal_actions(state))
                for s in (state, c, ref):
                    apply(s, a)
                self.assertEqual(c.players, ref.players)
                self.assertEqual(c.stack, ref.stack)
                self.assertEqual(c.rng.getstate(), ref.rng.getstate())
                self.assertEqual(state.players, ref.players)
                step += 1


if __name__ == "__main__":
    unittest.main()
