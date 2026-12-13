# CodeRed --- Framework Intelligence

## Work Summary and Technical Handover

**Owner:** Yana\
**Repository:** `https://github.com/nipunkrishna48/codered.git`\
**Working branch:** `feature/yana-framework-intelligence`\
**Latest confirmed feature commit:** `a53dc1a`\
**Integration branch:** `integration/nipun-yana`

------------------------------------------------------------------------

## 1. Overview

Yana's contribution to CodeRed is the Framework Intelligence / Project
Intelligence layer. Its purpose is to inspect project manifests and
framework-specific signals, identify the technologies and frameworks
used by a repository, and provide project context that can be consumed
by the wider analysis pipeline.

The work is intended to complement: - Saksham's source-analysis and
parsing layer. - Nipun's graph intelligence layer. - The wider CodeRed
backend and main website.

The available development record confirms an implementation on
`feature/yana-framework-intelligence`, followed by integration with
Nipun's work on `integration/nipun-yana`.

**Important scope note:** This report records the files and checks
confirmed in the available development history. It does not claim that
every originally allocated API, MCP, CLI, or cross-language
service-linking capability was completed unless supported by
implementation evidence.

------------------------------------------------------------------------

## 2. Responsibility and Scope

The team-level responsibility assigned to Yana was described as: -
Framework adapters. - Cross-language service linking. - APIs. - MCP. -
CLI. - Integration.

The confirmed implementation files show a Project Intelligence package
focused on: - Framework detector abstractions. - Framework detection
logic. - Manifest scanning. - Project-intelligence pipeline
orchestration. - Workspace access guard logic.

The precise extent of cross-language service linking, REST API exposure,
MCP support, and CLI support is not established by the available
implementation record and should be verified against the current branch
before being listed as completed deliverables.

------------------------------------------------------------------------

## 3. Technical Environment

The confirmed implementation is part of the CodeRed backend and uses
Python.

The available record confirms: - Python backend modules. - Framework and
project-manifest detection. - A pipeline smoke test. - Python bytecode
compilation validation using `compileall`.

Specific package versions and a complete dependency inventory for Yana's
module were not present in the available handover information.

------------------------------------------------------------------------

## 4. Files Implemented

The following files were reported on Yana's feature branch:

  ------------------------------------------------------------------------------------------------
  File                                                         Responsibility
  ------------------------------------------------------------ -----------------------------------
  `backend/project_intelligence/__init__.py`                   Package initialization and public
                                                               exports

  `backend/project_intelligence/frameworks/base.py`            Base abstractions/interfaces for
                                                               framework intelligence

  `backend/project_intelligence/frameworks/detectors.py`       Framework detection logic

  `backend/project_intelligence/manifests/scanner.py`          Project manifest scanning

  `backend/project_intelligence/services/pipeline.py`          Project-intelligence pipeline

  `backend/project_intelligence/services/workspace_guard.py`   Workspace access/safety guard
  ------------------------------------------------------------------------------------------------

The exact public classes, method signatures, supported framework
catalogue, and detailed detection rules should be confirmed from the
current source files before being documented as API guarantees.

------------------------------------------------------------------------

## 5. Functional Work and Validation

### 5.1 Framework and project detection

The implementation includes framework detection and project-manifest
scanning.

The recorded pipeline smoke test used the repository's frontend project
and: - Found `frontend/package.json`. - Detected React. - Detected
Vite. - Returned a confidence value of `0.8`.

This is evidence of a working detection path for that test project. It
is not a claim that all frameworks or manifest formats have been tested.

### 5.2 Pipeline validation

The project-intelligence pipeline was exercised through a smoke test.
The recorded result showed that manifest discovery and framework
detection were connected through the pipeline.

### 5.3 Workspace guard and read-only checks

A local verification run reported successful checks for: - Workspace
guard. - Manifest scanner. - Framework detector. - Project-intelligence
pipeline. - Read-only behaviour.

The detailed test names, assertions, and full test output were not
available in the handover record.

### 5.4 Python compilation

`compileall` was reported as passing for the implementation.

### 5.5 Dedicated tests

The initial feature-branch review noted that dedicated tests were not
present in the committed feature-branch tree at that point.

During integration, a `test_project_intelligence.py` test file was
added. The combined integration branch was subsequently reported to have
**111 backend tests passing**.

The 111-test result belongs to the combined `integration/nipun-yana`
branch at that point; it should not be represented as 111 tests written
exclusively for Yana's module.

------------------------------------------------------------------------

## 6. Git and Integration History

  ---------------------------------------------------------------------------
  Item                                Confirmed value
  ----------------------------------- ---------------------------------------
  Feature branch                      `feature/yana-framework-intelligence`

  Feature commit                      `a53dc1a`

  Integration branch                  `integration/nipun-yana`

  Integration status                  Yana's work was integrated with Nipun's
                                      graph-engine work

  Combined backend test result        111 tests reported passing

  Integration branch push             Reported as pushed
  ---------------------------------------------------------------------------

The available record also mentions a local verification revision
identified as `a53dca1` for guard, scanner, detector, pipeline, and
read-only checks. Treat this as a reported local verification reference,
not as the confirmed feature commit; the confirmed feature commit is
`a53dc1a`.

------------------------------------------------------------------------

## 7. Integration with the Other CodeRed Modules

The intended data flow is:

1.  **Saksham --- Source Analyzer:** Produces normalized source-analysis
    information.
2.  **Yana --- Framework Intelligence:** Scans project manifests and
    detects framework/project context; the wider assigned scope also
    includes framework adapters and service-linking responsibilities.
3.  **Nipun --- Graph Intelligence:** Consumes normalized source and
    framework facts to construct and query graph intelligence.

The shared integration design describes Saksham as producing an
`AnalysisBundle`, with Yana adding framework, service, and configuration
entities/relationships before Nipun's graph engine consumes the enriched
bundle.

The exact final schema mapping and the extent to which Yana's current
implementation emits all of those entities and relationships should be
verified during the next combined integration pass.

------------------------------------------------------------------------

## 8. Known Evidence Gaps / Items to Verify

The following items should be checked against the current branch before
making stronger completion claims:

-   Exact supported framework list and detection rules.
-   Public classes and method signatures in the detector base and
    detector implementation.
-   Exact manifest formats supported by the scanner.
-   Workspace guard rules and threat model.
-   Whether cross-language service links are implemented and tested.
-   Whether REST endpoints, MCP tools, and CLI commands are implemented.
-   Whether the package exposes a stable normalized output contract for
    Saksham and Nipun.
-   Dedicated test coverage on the feature branch, separately from
    combined integration tests.
-   Current integration-branch commit hash and current test count.

These are verification items, not assertions that the features are
absent.

------------------------------------------------------------------------

## 9. Handover and Next Steps

The next integration phase is to bring Saksham's Source Analyzer into
the existing combined branch and verify the complete pipeline.

Recommended sequence:

1.  Start from the latest `integration/nipun-yana` branch.
2.  Confirm Yana's framework-intelligence files and tests are present.
3.  Integrate Saksham's Source Analyzer against the shared
    `AnalysisBundle` contract.
4.  Verify manifest/framework context is preserved alongside normalized
    source facts.
5.  Verify the enriched analysis data is accepted by Nipun's graph
    engine.
6.  Run the complete backend suite and repository-level integration
    tests.
7.  Connect the stable combined backend to the main CodeRed website.
8.  Run end-to-end tests before merging the integration branch into
    `main`.

------------------------------------------------------------------------

## 10. Completion Summary

Yana's confirmed contribution includes a Project Intelligence package
with: - Framework detector abstractions. - Framework detection logic. -
Project manifest scanning. - A project-intelligence pipeline. -
Workspace guard logic.

The feature was committed on `feature/yana-framework-intelligence` as
`a53dc1a`, then integrated with Nipun's graph-engine work on
`integration/nipun-yana`.

A React/Vite detection smoke test, Python compilation, and local
guard/scanner/detector/pipeline/read-only checks were reported as
passing. The combined integration branch was later reported to pass 111
backend tests.

**Status:** Framework Intelligence implementation and initial
integration with Nipun's work were reported complete. Further combined
integration with Saksham and verification of the broader API/MCP/CLI
scope remain part of the team integration phase.
