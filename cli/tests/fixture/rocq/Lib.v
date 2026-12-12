(* A small library standing in for a real development. *)
Definition double (n : nat) := n + n.

Fixpoint even (n : nat) : bool :=
  match n with 0 => true | 1 => false | S (S k) => even k end.

Inductive shape := square (side : nat) | rect (width height : nat).

Definition area (s : shape) :=
  match s with square a => a * a | rect w h => w * h end.

Lemma even_double n : even (double n) = true.
Proof.
  unfold double. induction n as [|n IH]; [reflexivity|].
  simpl. rewrite <- plus_n_Sm. exact IH.
Qed.
