# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.

PYTHON ?= python3
# unittest durations are available from Python 3.12; retain older runtimes.
UNITTEST_TIMING ?= $(shell $(PYTHON) -c "import sys; print('--durations=20' if sys.version_info >= (3, 12) else '')")
CC ?= cc
EFFECT_ACK_C90_CFLAGS ?= -std=c90 -pedantic -Wall -Wextra -Werror

.PHONY: test compile effect-ack-core-compile effect-ack-core-test scientific-bundle-test adaptive-cognition-test anticipation-contract runtime-contract tool-cache-contract ai-runtime-contract interaction-archive-test release-automation evidence-contract-test workflow-executor-mesh-contract repository-terminal-test launcher unit conformance security license seed e2e integrity backlog-next run-api clean

compile: effect-ack-core-compile
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m py_compile qikvrt.py tools/qikvrt_runtime_logger.py tools/qikvrt_subprocess.py tools/qikvrt_initial_acceptance_gate.py tools/qikvrt_integrity.py tools/qikvrt_tool_cache.py tools/ai_runtime_bootloader.py tools/qikvrt_master_acceptance_gate.py tools/qikvrt_cicd_publish.py tools/qikvrt_seed_common.py tools/qikvrt_workflow_executor.py tools/qikvrt_anticipation.py tools/qikvrt_validate_state_run.py tools/qikvrt_zenodo_actions.py tools/qikvrt_zenodo_metadata_edit.py tools/qikvrt_formalization_v2_zenodo.py tools/qikvrt_build_zenodo_manifest.py tools/qikvrt_status_zenodo.py tools/qikvrt_interaction_archive.py tools/qikvrt_global_completion.py tools/qikvrt_causal_distance_kernel_evidence.py tools/qikvrt_canonical_temporal_memory_kernel_evidence.py tools/qikvrt_vrtcore_zenodo_candidate.py tools/qikvrt_content_disposition_batch_001.py tools/qikvrt_content_disposition_batch_002_terminal.py tools/qikvrt_content_disposition_batch_002_corrected_candidate.py tools/qikvrt_content_disposition_batch_002_owner_acceptance.py tools/qikvrt_content_disposition_status_after_batch_002_acceptance.py tools/qikvrt_content_disposition_status_after_batch_002_acceptance_compat.py tools/qikvrt_content_disposition_batch_003_dispatch.py tools/qikvrt_zenodo_union_disposition.py release/observer-relative-retrocausality-current-synthesis-zenodo-v2/finalize_authorized_controls.py src/qikvrt_effect_ack.py src/qikvrt_api_handler.py src/qikvrt_github_api_shim.py scripts/qikvrt_api_client.py tests/test_integrity.py tests/test_ai_runtime_bootloader.py tests/test_launcher_runtime.py tests/test_effect_ack_conformance.py tests/test_effect_ack_release_workflows.py tests/test_formalization_v2_release_workflow.py tests/test_formalization_v2_zenodo.py tests/test_status_release_workflows.py tests/test_zenodo_actions.py tests/test_zenodo_metadata_clarification_candidates.py tests/test_qikvrt_zenodo_metadata_edit.py tests/test_status_zenodo.py tests/test_zenodo_manifest_builder.py tests/test_status_clarification_bundle.py tests/test_global_completion.py tests/test_content_disposition_batch_001.py tests/test_content_disposition_batch_002_terminal.py tests/test_content_disposition_batch_002_corrected_candidate.py tests/test_content_disposition_batch_002_owner_acceptance.py tests/test_content_disposition_status_after_batch_002_acceptance.py tests/test_content_disposition_batch_003_dispatch.py tests/test_zenodo_union_disposition.py tests/test_handler_unit.py tests/test_handler_security.py tests/test_api_client.py tests/test_interaction_archive.py tests/test_anticipation.py tests/test_license_transition.py tests/test_ietf_offline_render.py tests/test_seed_workflows.py tests/test_qikvrt_workflow_executor_mesh_contract.py tests/test_tcpip_e2e.py tests/test_canonical_temporal_memory_publication.py

effect-ack-core-compile:
	$(CC) $(EFFECT_ACK_C90_CFLAGS) -Iinclude -fsyntax-only src/effect_ack_core.c tests/test_effect_ack_core.c

effect-ack-core-test: effect-ack-core-compile
	CC="$(CC)" sh tests/test_effect_ack_core.sh

scientific-bundle-test:
	PYTHON="$(PYTHON)" sh tests/test_effect_ack_scientific_bundle.sh

adaptive-cognition-test:
	bash -n tools/qikvrt_adaptive_runtime.sh tests/test_adaptive_runtime.sh
	bash tests/test_adaptive_runtime.sh

anticipation-contract:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_anticipation
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_anticipation.py check >/dev/null

tool-cache-contract:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_tool_cache.py verify

.PHONY: offline-browser-precheck offline-browser-test
offline-browser-precheck: tool-cache-contract
	QIKVRT_OFFLINE_CLIENT_DIR="$(CURDIR)/docs/monitor/offline" node runtime/offline/browser-tests/browser.test.mjs --precheck

.PHONY: offline-browser-install-diagnosis-test
offline-browser-install-diagnosis-test: tool-cache-contract
	node --test runtime/offline/browser-tests/apt-diagnosis.test.mjs runtime/offline/browser-tests/webkit-apt-cache.test.mjs

test: offline-browser-install-diagnosis-test

offline-browser-test: offline-browser-precheck
	QIKVRT_OFFLINE_CLIENT_DIR="$(CURDIR)/docs/monitor/offline" node runtime/offline/browser-tests/browser.test.mjs

runtime-contract: tool-cache-contract
	sh -n tools/bootstrap-gh.sh tools/bootstrap-runtime.sh
	sh -n tests/test_runtime_bootstrap.sh
	sh tools/bootstrap-gh.sh --help >/dev/null
	sh tools/bootstrap-runtime.sh --help >/dev/null
	PYTHON="$(PYTHON)" sh tests/test_runtime_bootstrap.sh

ai-runtime-contract:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_specification_review
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_ai_runtime_bootloader tests.test_ai_onboarding
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/ai_runtime_bootloader.py --help >/dev/null

interaction-archive-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_interaction_archive
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_interaction_archive.py --help >/dev/null

release-automation:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_effect_ack_release_workflows tests.test_workflow_action_runtime_pins tests.test_formalization_v2_release_workflow tests.test_formalization_v2_zenodo tests.test_status_release_workflows tests.test_zenodo_actions tests.test_zenodo_metadata_clarification_candidates tests.test_qikvrt_zenodo_metadata_edit tests.test_status_zenodo tests.test_zenodo_manifest_builder tests.test_status_clarification_bundle tests.test_publication_router tests.test_global_completion tests.test_content_disposition_batch_002_terminal tests.test_content_disposition_batch_002_corrected_candidate tests.test_content_disposition_batch_002_owner_acceptance tests.test_content_disposition_status_after_batch_002_acceptance tests.test_content_disposition_batch_003_dispatch tests.test_transactional_workflow_trigger
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tests/test_content_disposition_batch_001.py
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tests/test_zenodo_union_disposition.py

evidence-contract-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_retrocausality_experiment
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_archive_get_causal_journal
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m py_compile tools/qikvrt_zenodo_publish.py tools/qikvrt_zenodo_corpus_proof.py tools/qikvrt_zenodo_machine_proof.py tools/qikvrt_vrtcore_zenodo_publication_controls.py release/observer-relative-retrocausality-current-synthesis-zenodo-v2/finalize_authorized_controls.py tools/qikvrt_canonical_temporal_memory_kernel_evidence.py scripts/issue_agent/validate.py tests/issue_agent/test_validate.py tests/test_authority_mirror_equality_receipt.py tests/test_canonical_closing_status_article.py tests/test_charter_zenodo.py tests/test_qikvrt_self_disclosure.py tests/test_virtual_past_reception.py tests/test_quantum_classical_runtime_article.py tests/test_canonical_temporal_memory_publication.py tests/test_vrtcore_h56_zenodo_candidate.py tests/test_vrtcore_zenodo_publication_controls.py tests/test_observer_relative_retrocausality_zenodo_finalizer.py tests/test_zenodo_corpus_inventory_failure_receipt.py tests/test_zenodo_corpus_proof.py tests/test_zenodo_machine_proof_policy.py
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_canonical_temporal_memory_kernel_evidence.py --static-only >/dev/null
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_causal_distance_kernel_evidence tests.issue_agent.test_validate tests.test_authority_mirror_equality_receipt tests.test_canonical_closing_status_article tests.test_charter_zenodo tests.test_qikvrt_self_disclosure tests.test_virtual_past_reception tests.test_quantum_classical_runtime_article tests.test_canonical_temporal_memory_publication tests.test_vrtcore_h56_zenodo_candidate tests.test_vrtcore_zenodo_publication_controls tests.test_observer_relative_retrocausality_zenodo_finalizer tests.test_zenodo_corpus_inventory_failure_receipt tests.test_zenodo_corpus_proof tests.test_zenodo_machine_proof_policy

workflow-executor-mesh-contract:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host.AuthoritySuccessionModelTests
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_workflow_executor_mesh_contract tests.test_seed_workflows tests.test_qikvrt_reflexive_repository_watchdog tests.test_qikvrt_required_review_gate tests.test_qikvrt_requested_review_executor tests.test_qikvrt_expected_head_promotion tests.test_self_host_provider.RepositoryIONOSReadonlyTests
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_workflow_executor.py snapshot --expect-head "$$(git rev-parse --verify HEAD^{commit})" --json >/dev/null

.PHONY: owner-reminders-test
owner-reminders-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_owner_reminders
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_owner_reminders.py >/dev/null

test: owner-reminders-test issue-agent-test

# What lets the repository continue by itself, and every other module no target ran until 26 December 2026.
# The packages come from the pinned wheels, unless this Python has them. A missing package is an error, never a skip.
.PHONY: repository-autonomy-test
repository-autonomy-test:
	set -eu; py="$(PYTHON)"; \
	if ! PYTHONNOUSERSITE=1 $$py -c 'import cryptography, yaml' 2>/dev/null; then \
	  venv=$$(mktemp -d); trap 'rm -rf "$$venv"' EXIT; $$py -m venv "$$venv"; py="$$venv/bin/python"; \
	  $$py -I -m pip --isolated --disable-pip-version-check install -q --require-hashes --no-deps --only-binary=:all: -r runtime/toolchains/requirements-required-test.txt; \
	fi; \
	export PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1; \
	for script in tests/test_adversarial_properties.py tests/test_effect_ack_hardening_temdd.py tests/test_reconciliation_temdd.py tests/test_runtime_enforcement.py tests/test_shared_core.py; do $$py -B $$script; done; \
	$$py -B -m unittest tests.test_qikvrt_artifact_succession tests.test_qikvrt_auto_merge tests.test_qikvrt_backlog_executor tests.test_qikvrt_effect_ack_http_terminal tests.test_qikvrt_fenced_branch_request tests.test_qikvrt_gemini_adapter tests.test_qikvrt_integration_queue tests.test_qikvrt_k7_observation tests.test_qikvrt_megast_executor tests.test_qikvrt_megast_rehearsal tests.test_qikvrt_obligation_inventory tests.test_qikvrt_publication_overview tests.test_qikvrt_pr_sync tests.test_qikvrt_self_development tests.test_qikvrt_sequence_mirror tests.test_qikvrt_temdd_public_proxy tests.test_qikvrt_writer_bootstrap tests.test_qikvrt_writer_fence tests.test_qikvrt_writer_fencing_temdd tests.test_ai_bootstrap_knowledge_corpus tests.test_ai_entrypoint_continuous_optimization tests.test_ai_personal_working_memory_origin_and_attribution tests.test_aphorism_corpus_v2 tests.test_bootstrap_authority_contract tests.test_commissioning_readiness tests.test_completion_certificate_completeness tests.test_content_disposition_batch_003_live_index_append tests.test_content_disposition_batch_003_subject_2581811b342e505d tests.test_continuation_frontier tests.test_continuation_sampler tests.test_corpus_closure_overlay tests.test_corpus_status_temporal_precedence tests.test_effect_ack_attestation_binding tests.test_falsification_probe tests.test_falsification_verify tests.test_formalization_v2_archive_content_regression tests.test_generalprobe_qualification tests.test_golive_preflight tests.test_historical_validity_acceptance tests.test_human_machine_interface_adaptation tests.test_hybrid_logical_clock tests.test_iac_input_check tests.test_load_nfr tests.test_m68k_witness_equivalence tests.test_minimal_recovery_theorem_orientation_and_universalization tests.test_next_backlog_item tests.test_orchestration_manifest tests.test_package_release_store_reproducible tests.test_pdf_link_check tests.test_pre_spacetime_ontology_zenodo_effect_ack tests.test_public_min_quality tests.test_qikvrt_readonly_retry_pins tests.test_qikvrt_storm_consumer_guards tests.test_qikvrt_storm_noop_credential_hold tests.test_r11_read_only_observation_dispatch_contract tests.test_r11_read_only_observation_dispatch_contract_v2 tests.test_reconfiguration_invariant tests.test_refinement_conformance tests.test_round_trip_final_byte_freeze tests.test_round_trip_publication_requirement tests.test_round_trip_zenodo_bundle_freeze tests.test_scale_consolidate_contract tests.test_survival_connectability_kernel_evidence_tool tests.test_survival_connectability_publication tests.test_temdd_time_dimension tests.test_unified_world_formula_consolidation tests.test_universal_ontology_claim_closure tests.test_universal_terminal_compose_temdd tests.test_vps_install tests.test_vrtcore_relational_causality_publication tests.test_wise_web_entry_spec

test: repository-autonomy-test

repository-terminal-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_repository_terminal

integrity:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tests/test_integrity.py
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_integrity.py verify

launcher:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tests/test_launcher_runtime.py

backlog-next:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_next_backlog_item.py

unit:
	$(PYTHON) tests/test_handler_unit.py

conformance:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m unittest -v tests.test_effect_ack_conformance tests.test_effect_ack_wire tests.test_effect_ack_http_service tests.test_eap_mirror_client

security:
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -B -m unittest -v tests.test_handler_security tests.test_api_client tests.test_qikvrt_ionos_dns tests.test_qikvrt_ionos_web

license:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_license_transition

seed:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_seed_common.py config-check --root .
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_seed_workflows tests.test_mirror_lifecycle_publication
	@for script in tools/qikvrt_seed_*.sh; do sh -n "$$script"; done

e2e:
	$(PYTHON) tests/test_tcpip_e2e.py

test: compile integrity effect-ack-core-test scientific-bundle-test adaptive-cognition-test anticipation-contract runtime-contract ai-runtime-contract interaction-archive-test release-automation evidence-contract-test workflow-executor-mesh-contract repository-terminal-test launcher conformance unit security license seed e2e
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_integrity.py verify

run-api:
	@test -n "$(QIKVRT_API_TOKEN)" || (echo "BLOCK: set QIKVRT_API_TOKEN" >&2; exit 2)
	@test -n "$(QIKVRT_API_TOKEN_EXPIRES_UTC)" || (echo "BLOCK: set QIKVRT_API_TOKEN_EXPIRES_UTC" >&2; exit 2)
	@test -n "$(QIKVRT_ALLOWED_REPOSITORY)" || (echo "BLOCK: set QIKVRT_ALLOWED_REPOSITORY=owner/repo" >&2; exit 2)
	@test -n "$(QIKVRT_API_PRINCIPAL)" || (echo "BLOCK: set QIKVRT_API_PRINCIPAL" >&2; exit 2)
	PYTHONNOUSERSITE=1 $(PYTHON) $(if $(filter 1,$(QIKVRT_PRODUCTION_ENVIRONMENT_ENABLED) $(QIKVRT_PUBLICATION_REST_ENABLED)),-B,-S) src/qikvrt_github_api_shim.py

.PHONY: mcp-conformance-test
mcp-conformance-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_mcp_e2e tests.test_qikvrt_mcp_adapter tests.test_mcp_integration tests.test_seed_mcp_governance
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m py_compile scripts/qikvrt_mcp_probe.py

test: mcp-conformance-test

.PHONY: eu-ai-act-evidence-gate-test
eu-ai-act-evidence-gate-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_eu_ai_act_evidence_gate
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tools/qikvrt_eu_ai_act_evidence_gate.py --json

test: eu-ai-act-evidence-gate-test

clean:
	rm -rf unit_state e2e_state .qikvrt/runtime .qikvrt/evidence .qikvrt/api .qikvrt/cache .qikvrt/release .qikvrt/interactions logs __pycache__ src/__pycache__ scripts/__pycache__ tests/__pycache__ tools/__pycache__


.PHONY: personal-firefox-boundary-test
personal-firefox-boundary-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_production_environment
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_publication_rest
	node tests/test_production_environment_ui.cjs
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_personal_firefox_capability_boundary
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_personal_assistant
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_personal_auth
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_personal_terminal_transition
	node tests/test_qikvrt_personal_auth_ui.cjs

test: personal-firefox-boundary-test

.PHONY: browser-assistant-ab-test
browser-assistant-ab-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_browser_assistant_ab

test: browser-assistant-ab-test

.PHONY: machine-verifiable-science-charter-test
machine-verifiable-science-charter-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tests/test_machine_verifiable_science_charter.py

test: machine-verifiable-science-charter-test

.PHONY: ruleset-authority-test
ruleset-authority-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_ruleset_authority_token_route

test: ruleset-authority-test

.PHONY: self-heal-materialization-test
self-heal-materialization-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_self_heal_pr_materializer tests.test_qikvrt_autonomous_pre_effect_controller tests.test_qikvrt_continuous_auto_repair

test: self-heal-materialization-test

.PHONY: autonomous-pr-continuation-test
autonomous-pr-continuation-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_autonomous_pr_continuation tests.test_qikvrt_autonomous_self_heal tests.test_qikvrt_expected_head_promotion tests.test_qikvrt_expected_head_promotion_contract

test: autonomous-pr-continuation-test

.PHONY: issue-agent-test
issue-agent-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest discover -s tests/issue_agent -p 'test_*.py' -v

.PHONY: digital-twin-sso-test
digital-twin-sso-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_digital_twin_sso_gate

test: digital-twin-sso-test

.PHONY: digital-twin-rest-test
digital-twin-rest-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v $(UNITTEST_TIMING) tests.test_qikvrt_digital_twin_rest

test: digital-twin-rest-test

.PHONY: public-qa-test
public-qa-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_public_qa_server tests.test_public_question_entrypoint
	PYTHONDONTWRITEBYTECODE=1 $(PYTHON) -m py_compile runtime/public_qa/server.py

test: public-qa-test

.PHONY: editorial-navigation-test
editorial-navigation-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B tests/test_editorial_navigation.py

test: editorial-navigation-test

.PHONY: repository-monitor-test self-host-test
repository-monitor-test:
	node --test docs/monitor/workspace.test.mjs
	node docs/monitor/observer.test.mjs
	node --test docs/monitor/monitor.test.mjs
	node --test docs/monitor/mesh-file.test.mjs

.PHONY: temdd-event-ledger-test
temdd-event-ledger-test: tool-cache-contract
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests/test_temdd_event_ledger.py tests/test_temdd_runtime_subject_binding.py

# The historical admission target is part of explicitly selected S1 runtimes.
# Generic portable callers retain their existing platform contract.
ifneq ($(filter self-host self-host-firefox self-host-systemd,$(QIKVRT_RUNTIME_PROFILE)),)
test: temdd-event-ledger-test
endif

self-host-test: tool-cache-contract temdd-event-ledger-test
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_publication
	node --test docs/monitor/mesh-file.test.mjs
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_provider
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_static tests.test_static_delivery_rest
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_temdd
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_eap
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_migration
	node --check docs/monitor/self-host.mjs
	node --check tools/qikvrt_mesh_monitor_readback.mjs

.PHONY: linux-packages-test
linux-packages-test: tool-cache-contract
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_debian

self-host-test: linux-packages-test

.PHONY: origin-adapter-test origin-adapter-browser-test
origin-adapter-test: tool-cache-contract
	QIKVRT_ORIGIN_FIXTURE_DIR="$(CURDIR)/.qikvrt/evidence/origin-adapter-fixture" $(PYTHON) -B -m unittest -v tests.test_self_host_temdd.OriginExportTests
	QIKVRT_ORIGIN_FIXTURE_DIR="$(CURDIR)/.qikvrt/evidence/origin-adapter-fixture" node --test docs/monitor/origin/origin.test.mjs

origin-adapter-browser-test: origin-adapter-test
	QIKVRT_ORIGIN_FIXTURE_DIR="$(CURDIR)/.qikvrt/evidence/origin-adapter-fixture" node --test docs/monitor/origin/origin.browser.test.mjs

.PHONY: self-host-container-test
self-host-container-test: tool-cache-contract
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_self_host_container tests.test_frozen_build_apt

test: self-host-container-test

.PHONY: live-authority-mirror-ab-contract
live-authority-mirror-ab-contract:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_live_authority_mirror_ab

test: live-authority-mirror-ab-contract

.PHONY: personal-retrieval-test
personal-retrieval-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_personal_retrieval
	node tests/test_qikvrt_personal_retrieval_ui.cjs

test: personal-retrieval-test

# Portable C90 companion to the Python runtime.
C90_OUTPUT_DIR ?= .qikvrt/cache/c90

.PHONY: c90 fixed-q16-compile fixed-q16-test benchmark-c90 c90-assembly
c90: effect-ack-core-test fixed-q16-test

fixed-q16-compile:
	$(CC) $(EFFECT_ACK_C90_CFLAGS) -pedantic-errors -Iinclude -fsyntax-only src/fixed_q16.c tests/test_fixed_q16.c tools/qikvrt_c90_benchmark.c

fixed-q16-test: fixed-q16-compile
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 CC="$(CC)" $(PYTHON) -B tests/test_fixed_q16.py

benchmark-c90:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 CC="$(CC)" $(PYTHON) -B tools/qikvrt_c90_benchmark.py

c90-assembly:
	mkdir -p "$(C90_OUTPUT_DIR)"
	$(CC) $(EFFECT_ACK_C90_CFLAGS) -pedantic-errors -O2 -Iinclude -S src/fixed_q16.c -o "$(C90_OUTPUT_DIR)/fixed_q16.s"

compile: fixed-q16-compile
test: fixed-q16-test

.PHONY: mesh-recovery-test
mesh-recovery-test: digital-twin-rest-test
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v $(UNITTEST_TIMING) tests.test_qikvrt_codec tests.test_qikvrt_feedback tests.test_qikvrt_standpoint_codex tests.test_qikvrt_mesh_recovery tests.test_qikvrt_authority_transition tests.test_qikvrt_github_authority_provider tests.test_qikvrt_pr_closure_engine tests.test_qikvrt_merge_priority tests.test_reciprocal_closure_step tests.test_reciprocal_devops_closure

test: mesh-recovery-test

.PHONY: native-archive-test
native-archive-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_native_archive

test: native-archive-test

.PHONY: roundtrip-chain-test
roundtrip-chain-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_autonomy_cycle tests.test_qikvrt_watchdog_checkpoint_ref tests.test_qikvrt_watchdog_readback tests.test_qikvrt_widening_waits tests.test_qikvrt_devops_ring

test: roundtrip-chain-test

.PHONY: qkc-test qkc-lib
# Shared library of the ANSI C core; tools/qikvrt_codec.py uses it when present.
qkc-lib:
	mkdir -p build
	$(CC) $(EFFECT_ACK_C90_CFLAGS) -O2 -fPIC -shared -Iinclude src/qkc.c -o build/libqkc.so

# QKC1 universal lossless codec: ANSI C (C90) core, bit-identical to tools/qikvrt_codec.py
qkc-test:
	$(CC) $(EFFECT_ACK_C90_CFLAGS) -O2 -Iinclude -fsyntax-only src/qkc.c src/qkc_cli.c
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 CC="$(CC)" $(PYTHON) -B -m unittest tests.test_qikvrt_codec tests.test_qikvrt_codec_c

.PHONY: qkc-hw-test
# QKC1 in hardware form: Verilog (Icarus), VHDL-2008 (GHDL), Lean proofs of the
# coder (QIKVRT_LEAN=<lean binary>), and the 68000 build under qemu-m68k.
qkc-hw-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest tests.test_qikvrt_codec_rtl

# Optional original-user-host adapter: inherited private env must not weaken bind policy.
.PHONY: original-adapter-systemd-test
original-adapter-systemd-test:
	PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1 $(PYTHON) -B -m unittest -v tests.test_qikvrt_original_adapter_systemd

test: original-adapter-systemd-test
self-host-test: original-adapter-systemd-test
