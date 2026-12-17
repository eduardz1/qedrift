(use-modules (gnu packages)
             (guix build-system gnu)
             (guix download)
             (guix gexp)
             (guix git-download)
             (guix packages)
             (guix profiles))

(define core (specification->package "rocq-core@9.2"))
(define rocq-stdlib
  (package
    (name "rocq-stdlib")
    (version "9.2.0")
    (source
     (origin
       (method git-fetch)
       (uri (git-reference
             (url "https://github.com/rocq-prover/stdlib")
             (commit (string-append "V" version))))
       (file-name (git-file-name name version))
       (sha256
        (base32 "1qqyqj9c4jfjyxw3ji1bhf6d97klcdzzpa8xsj0pwf0hfpqmh8y9"))))
    (build-system gnu-build-system)
    (arguments
     (list
      #:tests? #f
      #:phases
      #~(modify-phases %standard-phases
          (delete 'configure)
          (replace 'build
            (lambda* (#:key parallel-build? #:allow-other-keys)
              (invoke "make" "-C" "theories"
                      (format #f "-j~a"
                              (if parallel-build?
                                  (parallel-job-count) 1)))))
          ;; Next to rocq-core's theories, where ROCQLIB points in a profile.
          (replace 'install
            (lambda _
              (let ((target (string-append #$output
                             "/lib/ocaml/site-lib/coq/user-contrib/Stdlib")))
                (with-directory-excursion "theories"
                  (for-each (lambda (file)
                              (install-file file
                                            (string-append target "/"
                                                           (dirname file))))
                            (find-files "." "\\.(v|vo|glob)$")))))))))
    ;; OCaml sets OCAMLPATH, where Rocq's plugins find zarith, at build time
    ;; and, propagated, in a profile.
    (native-inputs (list (specification->package "which")))
    (propagated-inputs (list core
                             (specification->package "ocaml")
                             (specification->package "ocaml-findlib")))
    (home-page "https://rocq-prover.org/")
    (synopsis "Standard library of the Rocq Prover")
    (description
     "The Rocq standard library: the modules of the @code{Stdlib} namespace.")
    (license (@ (guix licenses) lgpl2.1))))

(packages->manifest (list rocq-stdlib (specification->package "python") (specification->package "python-pygments") (specification->package "typst")))
