(* proofmark: structured description of Rocq declarations.

   The proofmark tool loads this file ahead of generated commands:

     Ltac2 Eval pm_describe [@Lib; @Module; @name].
     Fail Ltac2 Eval pm_body [@Lib; @Module; @name].

   and reads records in a line protocol (other output is ignored):

     @@begin <path>            @@body <path>
     @@kind <kind>             @@dep <path> ...
     @@dep <path> ...          @@text ... @@/text
     @@text ... @@/text        @@/body
     @@end

   An inductive record has, per block, @@name <path> before the block's arity
   and @@constructor <path> before each constructor's type; names are for
   display only and not part of the fingerprint.

   kind is constant, inductive, constructor or variable. A constant is
   transparent exactly when `pm_body` prints a body record: it unfolds the
   constant by a single delta step (which fails for opaque ones) and then fails on purpose, so the
   surrounding `Fail` always succeeds. References are found by walking kernel
   terms; terms are printed with the caller's flags (Printing All and Fully
   Qualified for fingerprints). *)
From Ltac2 Require Import Ltac2 Message Constr Std Ind Control.

Ltac2 rec pm_join (ids : ident list) : message :=
  match ids with
  | [] => Message.of_string ""
  | [x] => Message.of_ident x
  | x :: rest => Message.concat (Message.of_ident x) (Message.concat (Message.of_string ".") (pm_join rest))
  end.

Ltac2 pm_path (r : Std.reference) : message := pm_join (Env.path r).

Ltac2 pm_tag (s : string) (m : message) : unit :=
  Message.print (Message.concat (Message.of_string s) m).

Ltac2 rec pm_refs (f : Std.reference -> unit) (c : constr) : unit :=
  match Constr.Unsafe.kind c with
  | Constr.Unsafe.Constant k _ => f (Std.ConstRef k)
  | Constr.Unsafe.Ind i _ => f (Std.IndRef i)
  | Constr.Unsafe.Constructor k _ => f (Std.ConstructRef k)
  | Constr.Unsafe.Case ci _ _ _ _ =>
      f (Std.IndRef (Constr.Unsafe.Case.inductive ci)); Constr.Unsafe.iter (pm_refs f) c
  | Constr.Unsafe.Proj p _ _ =>
      f (Std.IndRef (Proj.ind p)); Constr.Unsafe.iter (pm_refs f) c
  | _ => Constr.Unsafe.iter (pm_refs f) c
  end.

(* Dependencies and printed text of one term. *)
Ltac2 pm_term (c : constr) : unit :=
  pm_refs (fun r => pm_tag "@@dep " (pm_path r)) c;
  Message.print (Message.of_string "@@text");
  Message.print (Message.of_lconstr c);
  Message.print (Message.of_string "@@/text").

Ltac2 pm_upto (n : int) (f : int -> unit) : unit :=
  let rec go i := if Int.lt i n then (f i; go (Int.add i 1)) else () in go 0.

Ltac2 pm_describe (ids : ident list) : unit :=
  match Env.get ids with
  | None => pm_tag "@@missing " (pm_join ids)
  | Some r =>
      pm_tag "@@begin " (pm_path r);
      (match r with
       | Std.ConstRef _ =>
           pm_tag "@@kind " (Message.of_string "constant");
           pm_term (Constr.type (Env.instantiate r))
       | Std.IndRef i =>
           pm_tag "@@kind " (Message.of_string "inductive");
           let data := Ind.data i in
           pm_upto (Ind.nblocks data) (fun j =>
             let block := Ind.get_block data j in
             pm_tag "@@name " (pm_path (Std.IndRef (Ind.repr block)));
             pm_term (Constr.type (Env.instantiate (Std.IndRef (Ind.repr block))));
             pm_upto (Ind.nconstructors block) (fun k =>
               let c := Std.ConstructRef (Ind.get_constructor block k) in
               pm_tag "@@constructor " (pm_path c);
               pm_term (Constr.type (Env.instantiate c))))
       | Std.ConstructRef k =>
           pm_tag "@@kind " (Message.of_string "constructor");
           pm_tag "@@dep " (pm_path (Std.IndRef (Constructor.inductive k)))
       | Std.VarRef _ =>
           pm_tag "@@kind " (Message.of_string "variable");
           pm_term (Constr.type (Env.instantiate r))
       end);
      Message.print (Message.of_string "@@end")
  end.

Ltac2 pm_body (ids : ident list) : unit :=
  match Env.get ids with
  | Some (Std.ConstRef c) =>
      let r := Std.ConstRef c in
      (* Delta on this constant only: `unfold` would also beta-iota normalize. *)
      let delta := { Std.rStrength := Std.Norm; Std.rBeta := false; Std.rMatch := false;
                     Std.rFix := false; Std.rCofix := false; Std.rZeta := false;
                     Std.rDelta := false; Std.rConst := [r] } in
      let term := Env.instantiate r in
      let body := Std.eval_cbv delta term in
      (* An opaque constant either fails above or is left as it is. *)
      if Constr.equal body term then () else
        (pm_tag "@@body " (pm_path r);
         pm_term body;
         Message.print (Message.of_string "@@/body"))
  | _ => ()
  end;
  Control.zero (Tactic_failure None).
