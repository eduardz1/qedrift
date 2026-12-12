(* Formal counterparts of the labelled elements of ../main.typ. *)
From Fixture Require Import Lib.

Definition double_def := double.

Theorem double_even n : even (double n) = true.
Proof. exact (even_double n). Qed.

Theorem relation_ok n : double n = 2 * n.
Proof. unfold double. simpl. rewrite <- plus_n_O. reflexivity. Qed.

Theorem area_theorem w : area (square w) = area (rect w w).
Proof. reflexivity. Qed.

Definition area_theorem__shape := shape.
