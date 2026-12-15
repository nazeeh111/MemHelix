# Validation boundaries

## Live evidence

Run `python -m unittest tests.test_store.Persistence.test_deleted_memory_stays_absent_after_migration_and_rollback -v`. This regression opens a fresh on-disk database, removes a task, an expired linked outcome and a descendant with two parents, and corrects an independent fact. It reopens the file for each selective switch, full rebuild and rollback, then checks application reads and the source, card and posting tables. It also tries replaying withdrawn bytes.

The graph test in `tests/test_lifecycle.py` independently propagates withdrawals among declared parents and compares the resulting membership across 144 operations. It reopens between operations, changes policies, checks every retired ID and checks for the generated marker bytes in the closed SQLite files. This is a bounded test of those files. It offers no physical erasure guarantee for snapshots, backups, earlier exports, unrelated paraphrases or operating-system storage.

The reader isolation test pauses a writer during replacement. A second connection can still query the prior committed revision until the writer commits. The failure injection test interrupts a rebuild, then checks that the old index and revision remain intact. Session tests use an explicit policy where adding one source within a session would change the next write. The service and reward simulation must agree on plans, terms, ranks and citations.

## Live interfaces

`MEMHELIX_TCP_TEST=1 python -m unittest discover -v` enables the live TCP check. CI installs the package and uses a real client. The stream service and an in-process HTTP parser test also run without network access. The packaged walkthrough is static and uses only synthetic inputs. The browser viewer is a read-only client. It does not subscribe to updates, so refresh it after a concurrent change. Refresh clears the current view and supersedes pending requests, including a delayed error. Run `node --test tests/inspector.test.mjs` with Node 20 or newer and the Python environment active to exercise out-of-order results. A minimal document interface also runs the offline walkthrough against the actual demo output. These are functional checks of the JavaScript controller, without browser layout testing.

## Interpretation

* No external task action executes. A select value is inert. A receipt with several task parents remains visible as conflicting evidence and issues no selection. Check the explicit receipt endpoint before making decisions that depend on completion.
* The color test covers generated swatches. The public runs use captioned dialogue. The image extractor has no object recognition and cannot describe arbitrary photographs.
* All migration results are conditional on the retained evidence ledger. Rebuilding from original bytes alone has less information in the source-expiry condition. Rebuilding from previously extracted observations would remove this asymmetry.
* The bootstrap pairs entire histories and seeds. The generated families share a vocabulary and templates. Public sample sizes are four and six histories. No policy is selected using these final outcomes.
* The fixed-ranker comparison uses the initial E0 network to rank all four reports while each candidate still trains. The first proposal is shared and no subsequent changes pass. `python -m research.check_results` independently replays 40 ranking distributions across both methods and all seeds, verifies matched training steps, and checks the selected weights for equality. The experiment cannot establish that a larger or open-ended search would also tie.

## Rebuilding from the same retained evidence

This additional control was designed after seeing the main results. It does not affect promotion. The published rebuild ingests available originals. A stricter comparison asks whether creating every posting again from the same retained extractions gives different answers from selective migration. We expect equal search behavior under equal evidence. We report misses even if this expectation fails.

Use the same 64 synthetic migration histories, all five seeds, and the eight-expired-original condition. In a fresh trial database, perform a selective dry run under a savepoint. Read the ordered cards, undo that dry run, clear the derived index, confirm that both cards and postings are empty, then recompile every card from retained extractions and commit. Compare the ordered source, plan and key tuples before committing. Materialization revision metadata may differ. Continue through the suffix, withdrawal, correction, rollback and reopen with the original evaluator. Compare per-history counts and paired estimates to the archived selective arm. No other model, training, feedback or source-retention change is allowed.

The evidence for all 320 pairs comprises ordered cards at the switch and aggregate counts per history and seed afterward. Count agreement alone cannot establish identical answers on individual questions. A separate generated regression fixture in `tests/test_reindex.py` compares each read across two databases, including abstentions, answer strings, actions, ranked evidence and the chosen citation. Content hashes replace random record IDs for this comparison. The revision that originally materialized a posting may legitimately differ. This check concerns the logical index. Both arms use the same compiler.

The full-plan timer includes index removal, the empty-index check and recompilation. The overall switch timer includes the dry run, comparison and commit. The selective dry run always happens first and may warm caches. Absolute timings describe the control workload and do not estimate a speed advantage. This is a research diagnostic on disposable databases. The service API retains its original migration modes.
