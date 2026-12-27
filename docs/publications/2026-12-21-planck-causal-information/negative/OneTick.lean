-- must be rejected: one tick reaches an orthogonal state
example : ∀ h : Fin 5, 0 < h.val → 2 * h.val ≤ 1 * h.val := by decide
