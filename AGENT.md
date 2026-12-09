> **Note:** the scripts specified below (FITModules creation, demo zip creation, SBOM validation)
> are now steps of `fit_release.py`. See [README.md](README.md) for usage. This file is kept as the
> original specification.

# General script rules:
1. Use argparse for argument parsing.
2. Have -h option to explain what the script does, how to use the script.
3. Add explaination to each argument.
4. Argument input is a .json file.
# FITModules Creation:
0. Input:
   - Path to source module
   - Path to english apn
   - Path to japan apn
   - Module name, example: dtc
   - Module version: 4.70
1. Copy fitmodules source to a temporary folder, fit module contain:
   - r_dtc_rx_v4.70
   - r_dtc_rx_v4.70_extend.mdf
   - r_dtc_rx_v4.70.xml
   - r_dtc_rx_v4.70.zip
2. Remove:
   - r_dtc_rx_v4.70.zip
3. Update pdf:
   - Delete current pdf file in.
   - Copy pdf file from input in.
   - Update pdf file in: 
     - \r_dtc_rx_v4.70\r_dtc_rx\doc\en\
     - \r_dtc_rx_v4.70\r_dtc_rx\doc\ja\
4. Zip `\r_dtc_rx_v4.70\r_dtc_rx` and `\r_dtc_rx_v4.70\r_config` back to `r_dtc_rx_v4.70.zip`

# r01an1819xx0470-rx-dtc-dmac2.zip creation:
0. Input:
   - Path to source package zip file
   - Path to source FITModules, FITModule
   - Module: 
     - name : dtc
     - version: 4.70
   - Path to APN:
     - english
     - japan
```json
//Example input .json
{
    "path_zip_package": "C:/Users/loc.vo-thanh/Desktop/SVN/FITModules_MP/20270129_1819_DTC_v4_70/r01an1819xx0470-rx-dtc-dmac2.zip",
    "dir_output": "tmp_output",
    "dir_FITModules": "",
    "module_info": {
      "name": "dtc",
      "version": "4.70"
    },
    "APN": {
      "english": "C:/Users/loc.vo-thanh/Desktop/SVN/ApplicationNote/10_DTC_Module/RVC_PDF/[2027.01.29]/r01an1819ej0470-rx-dtc-dmac2.pdf",
      "japan": "C:/Users/loc.vo-thanh/Desktop/SVN/ApplicationNote/10_DTC_Module/RVC_PDF/[2027.01.29]/r01an1819jj0470-rx-dtc-dmac2.pdf"
    }
  }
```
1. Copy `r01an1819xx0470-rx-dtc-dmac2.zip` source to tmp work dir.
2. In tmp work dir unzip `r01an1819xx0470-rx-dtc-dmac2.zip` to `r01an1819xx0470-rx-dtc-dmac2` folder, contain:
   - FITDemos
   - FITModules
   - r_dtc_rx_v4.70_sbom.json
   - r_dtc_rx_v4.70_sbom.spdx
   - r01an1819ej0470-rx-dtc-dmac2.pdf
   - r01an1819jj0470-rx-dtc-dmac2.pdf
3. Update `r01an1819xx0470-rx-dtc-dmac2`
   1.  Update FITDemos
   2.  Update FITModules
       1.  Copy content from "dir_FITModule" to `./r01an1819xx0470-rx-dtc-dmac2/FITModules`
       2.  Delete the `./r01an1819xx0470-rx-dtc-dmac2/FITModules/r_dtc_rx_v4.70` folder
   3.  Update APN
   5.  Update SBOM:
       1. Calculate SHA256 of `./r01an1819xx0470-rx-dtc-dmac2/FITModules/r_dtc_rx_v4.70.zip`
       2. Get current time, format: 2026-09-18T03:56:44Z
       3. Update `./r01an1819xx0470-rx-dtc-dmac2/FITModules/r_dtc_rx_V4.70_sbom.json`
          1. Requirement: this file have strict format, should update by search word and replace.
          2. Updated content:
             1. "created" : "2026-09-18T03:56:44Z" Update this field by using output of step 5.2
             2. "name" : "r_dtc_rx_v4.70_sbom", this field have this pattern: `r_<module>_rx_<version>_sbom`. Make sure `<module>` match `module_info.name` and replace `<version>` by `module_info.version` 
             3. "documentNamespace" : "https://www.renesas.com/spdx/r_dtc_rx_v4.70", this field have this pattern: `https://www.renesas.com/spdx/r_<module>_rx_<version>_sbom`. Make sure `<module>` match `module_info.name` and replace `<version>` by `module_info.version`
             4. "packages":
                1. "checksumValue" : "36024efc24f35018ac749b69c89471b010e076edbb235dc8e53f5c82093d6cb6" Update this field by using output of step 5.1
                2. "name" : "r_dtc_rx_v4.70"
                3. "packageFileName" : "r_dtc_rx_v4.70.zip"
                4. "versionInfo" : "v4.70"

          3. File content for reference:
            ```json
            {
            "SPDXID" : "SPDXRef-DOCUMENT",
            "spdxVersion" : "SPDX-2.3",
            "creationInfo" : {
                "created" : "2026-09-18T03:56:44Z",
                "creators" : [ "Organization: Renesas Electronics Corporation" ],
                "licenseListVersion" : "3.27"
            },
            "name" : "r_dtc_rx_v4.70_sbom",
            "dataLicense" : "CC0-1.0",
            "documentNamespace" : "https://www.renesas.com/spdx/r_dtc_rx_v4.70",
            "packages" : [ {
                "SPDXID" : "SPDXRef-package-r-dtc-rx",
                "checksums" : [ {
                "algorithm" : "SHA256",
                "checksumValue" : "36024efc24f35018ac749b69c89471b010e076edbb235dc8e53f5c82093d6cb6"
                } ],
                "copyrightText" : "Renesas Electronics Corporation. All rights reserved.",
                "description" : "See the documentation included in the package.",
                "downloadLocation" : "https://www.renesas.com/document/scd/rx-family-dtc-module-using-firmware-integration-technology",
                "filesAnalyzed" : false,
                "homepage" : "https://www.renesas.com/software-tool/fit",
                "licenseConcluded" : "BSD-3-Clause",
                "licenseDeclared" : "BSD-3-Clause",
                "name" : "r_dtc_rx_v4.70",
                "originator" : "Organization: Renesas Electronics",
                "packageFileName" : "r_dtc_rx_v4.70.zip",
                "supplier" : "Organization: Renesas Electronics",
                "versionInfo" : "v4.70"
            } ],
            "relationships" : [ {
                "spdxElementId" : "SPDXRef-DOCUMENT",
                "relationshipType" : "DESCRIBES",
                "relatedSpdxElement" : "SPDXRef-package-r-dtc-rx"
            } ]
            }
            ```
       4. Update `./r01an1819xx0470-rx-dtc-dmac2/FITModules/r_dtc_rx_V4.70_sbom.spdx`
          1. Requirement and step same as 5.3 but applied for `./r01an1819xx0470-rx-dtc-dmac2/FITModules/r_dtc_rx_V4.70_sbom.spdx`
          2. File content for reference:
            ```
            SPDXVersion: SPDX-2.3
            DataLicense: CC0-1.0
            DocumentNamespace: https://www.renesas.com/spdx/r_dtc_rx_v4.70
            DocumentName: r_dtc_rx_v4.70_sbom
            SPDXID: SPDXRef-DOCUMENT

            ## Creation Information
            Creator: Organization: Renesas Electronics Corporation
            Created: 2026-09-18T03:56:44Z
            LicenseListVersion: 3.27

            ## Relationships
            Relationship: SPDXRef-DOCUMENT DESCRIBES SPDXRef-package-r-dtc-rx

            ## Package Information
            PackageName: r_dtc_rx_v4.70
            SPDXID: SPDXRef-package-r-dtc-rx
            PackageVersion: v4.70
            PackageFileName: r_dtc_rx_v4.70.zip
            PackageSupplier: Organization: Renesas Electronics
            PackageOriginator: Organization: Renesas Electronics
            PackageDownloadLocation: https://www.renesas.com/document/scd/rx-family-dtc-module-using-firmware-integration-technology
            PackageChecksum: SHA256: 36024efc24f35018ac749b69c89471b010e076edbb235dc8e53f5c82093d6cb6
            PackageHomePage: https://www.renesas.com/software-tool/fit
            PackageLicenseConcluded: BSD-3-Clause
            PackageLicenseDeclared: BSD-3-Clause
            PackageCopyrightText: <text>Renesas Electronics Corporation. All rights reserved.</text>
            PackageDescription: <text>See the documentation included in the package.</text>
            FilesAnalyzed: false
            ```
   6.  Check SBOM files.
   7.  Remove old zip package in tmp work dir, rezip the package from `./r01an1819xx0470-rx-dtc-dmac2`
   8.  Copy updated zip package to output_dir

# SBOM validation:
1. Function input:
   1. path to sbom.json
   2. path to sbom.spdx
   3. path to sbom_result_image_dir
2. Function, this module will have 2 function:
   1. Validate
      1. Link to validate website: https://tools.spdx.org/app/validate/ ; this should be module variable/marcro (dont hardcoded)
      2. Upload SBOM to web
      3. Get validate result and check
      4. Snapshot validate result if passed and store to output_dir name sbom_json.png/sbom_spdx.png respectively
      5. If not pass any, print error and force stop
   2. Conformance checker
      1. Link to validate website: https://tools.spdx.org/app/ntia_checker/ ; this should be module variable/marcro (dont hardcoded)
      2. Upload SBOM to web
      3. Get validate result and check
      4. Snapshot validate result if passed and store to output_dir name sbom_json.png/sbom_spdx.png respectively
      5. If not pass any, print error and force stop
   3. Material for playwright:
      1. Validate:
        ```html
        <div class="starter-template">
        
        <div id="messages" class="messages" role="status" aria-live="polite"></div>

        <div class="panel panel-default">
        <div class="panel-heading">
        <p class="lead">Validate SPDX document</p>
        </div>
        <div class="panel-body">
            <form id="validateform" enctype="multipart/form-data" class="form-horizontal" method="post" aria-label="Validate SPDX document">
            <input type="hidden" name="csrfmiddlewaretoken" value="Qzk8azFWhziXdrUwkYGlkhfh67JD8uDaqkU2WqpDFIWP1MyXyLXihB4sJ5yBHhgS">
            <div class="form-narrow" style="text-align:center">
            <div class="form-group">
                    <label for="format">File format:</label>
                        <select name="format" id="format" aria-required="true">
                            <option value="0" data-value="0" selected="">— Select format —</option>
                            <option value="JSONLD">V3 JSON-LD</option>
                            <option value="JSON">V2 JSON</option>
                            <option value="RDFXML">V2 RDF/XML</option>
                            <option value="TAG">V2 Tag/Value</option>
                            <option value="XLS">V2 XLS Spreadsheet</option>
                            <option value="XLSX">V2 XLSX Spreadsheet</option>
                            <option value="XML">V2 XML</option>
                            <option value="YAML">V2 YAML</option>
                </select>
                </div>
            </div>
                <div id="drop-area" class="container" role="region" aria-label="File upload area">
                <p id="drop-instructions">Upload SPDX document using the button or by dragging and dropping onto the dashed region</p>
                <input type="file" id="file" onchange="handleFiles(this.files)" aria-label="Select SPDX document" aria-describedby="drop-instructions">
                <label class="button" for="file">Select file</label>
                <div class="file-name" aria-live="polite" aria-atomic="true"><b>Selected file:</b> r_dtc_rx_v4.70_sbom.json</div>
            </div>
            </form>

        <p id="warning-msg" hidden=""></p>
        <button id="validatebutton" name="validatebutton" class="btn btn-md btn-info btn-submit-center" type="button">Validate</button>

        <section id="result-section" class="result-section result-success" role="region" aria-label="Validation result" tabindex="-1">
            <div id="result-header" class="result-header result-success">
            <h2 id="result-title" class="result-title">Valid</h2>
            <button type="button" class="result-close" aria-label="Close result" onclick="hideResult()">×</button>
            </div>
            <div id="result-body" class="result-body"><p>This SPDX document is valid.</p></div>
        </section>
        </div>
        </div>
        <div class="tool-versions-container" style="color:#666; margin-top:1.2em; border-top:1px solid #e0e0e0; padding-top:0.6em; padding-left:20px;">
        Components used by this tool:
        <span style="white-space:normal;">
            <span class="tool-ver-item"><a href="https://github.com/spdx/tools-java">SPDX Java Tools</a>: <span style="color:#0097c4;">2.0.7</span></span>
            
            
            
        </span>
        </div>
        <style>
        .tool-versions-container, .tool-versions-container * { font-size: 13px !important; }
        .tool-ver-item { display: inline-block; vertical-align: middle; }
        .tool-ver-item + .tool-ver-item::before {
        content: "\B7";
        display: inline-block;
        margin: 0 6px;
        color: #ccc;
        font-weight: bold;
        font-size: 1.4em !important;
        line-height: 1;
        vertical-align: middle;
        position: relative;
        top: -0.1em;
        }
        </style>



            </div>
        ``` 
      2. Conformance check
        ```html
        <div class="starter-template">
                
        <div id="messages" class="messages" role="status" aria-live="polite"></div>

        <div class="panel panel-default">
        <div class="panel-heading">
        <p class="lead">Check conformance</p>
        </div>
        <div class="panel-body">
        <form id="checkform" enctype="multipart/form-data" class="form-horizontal" method="post" aria-label="Check SBOM conformance">
            <input type="hidden" name="csrfmiddlewaretoken" value="rMIsD6jyn3iAogkJ229snPKSJ2BPErxJ1ximpX3fLcWscBYagPqpk9z3m0qNdear">
            <div class="form-narrow" style="text-align:center">
            <div class="form-group">
            <label for="format">File format:</label>
            <select name="format" id="format" aria-required="true">
                <option value="0" data-value="0" selected="">— Select format —</option>
                <option value="SPDX3_JSON">V3 JSON-LD</option>
                <option value="JSON">V2 JSON</option>
                <option value="RDFXML">V2 RDF/XML</option>
                <option value="TAG">V2 Tag/Value</option>
                <option value="XML">V2 XML Spreadsheet</option>
            </select>
            </div>
            <div class="form-group">
            <label for="compliance">Compliance standard:</label>
            <select name="compliance" id="compliance">
                <option value="ntia" selected="">NTIA Minimum Elements</option>
                <option value="fsct3-min">CISA 2024 FSCT minimum expected</option>
            </select>
            </div>
            </div>
            <div id="drop-area" class="container" role="region" aria-label="File upload area">
            <p id="drop-instructions">Upload SPDX document using the button or by dragging and dropping onto the dashed region</p>
            <input type="file" id="file" onchange="handleFiles(this.files)" aria-label="Select SPDX document" aria-describedby="drop-instructions">
            <label class="button" for="file">Select file</label>
            <div class="file-name" aria-live="polite" aria-atomic="true"><b>Selected file:</b> r_dtc_rx_v4.70_sbom.json</div>
            </div>
        </form>

        <p id="warning-msg" hidden=""></p>
        <button id="checkbutton" name="checkbutton" class="btn btn-md btn-info btn-submit-center" type="button">Check conformance</button>

        <section id="result-section" class="result-section result-success" role="region" aria-label="Conformance check result" tabindex="-1">
            <div id="result-header" class="result-header result-success">
            <h2 id="result-title" class="result-title">Check complete</h2>
            <button type="button" class="result-close" aria-label="Close result" onclick="hideResult()">×</button>
            </div>
            <div id="result-body" class="result-body"><div class="res-container"><div class="conformance-res"><h3>NTIA Minimum Elements Conformance Results</h3><p>Conformant: <span class="status-pass">true</span></p><table><caption><strong>Uploaded filename:</strong> r_dtc_rx_v4.70_sbom.json <br><strong>SBOM name:</strong> r_dtc_rx_v4.70_sbom</caption><thead><tr><th scope="col">Requirement</th><th scope="col">Conformant</th></tr></thead><tbody><tr><td>All component names provided?</td><td><span class="status-pass">true</span></td></tr><tr><td>All component versions provided?</td><td><span class="status-pass">true</span></td></tr><tr><td>All component identifiers provided?</td><td><span class="status-pass">true</span></td></tr><tr><td>All component suppliers provided?</td><td><span class="status-pass">true</span></td></tr><tr><td>SBOM author name provided?</td><td><span class="status-pass">true</span></td></tr><tr><td>SBOM creation timestamp provided?</td><td><span class="status-pass">true</span></td></tr><tr><td>Dependency relationships provided?</td><td><span class="status-pass">true</span></td></tr></tbody></table></div></div></div>
        </section>
        </div>
        </div>
        <div class="tool-versions-container" style="color:#666; margin-top:1.2em; border-top:1px solid #e0e0e0; padding-top:0.6em; padding-left:20px;">
        Components used by this tool:
        <span style="white-space:normal;">
            
            <span class="tool-ver-item"><a href="https://github.com/spdx/tools-python">SPDX Python Tools</a>: <span style="color:#0097c4;">0.8.5</span></span><span class="tool-ver-item"><a href="https://github.com/spdx/spdx-python-model">SPDX Python Model</a>: <span style="color:#0097c4;">0.0.4</span></span>
            <span class="tool-ver-item"><a href="https://github.com/spdx/ntia-conformance-checker">NTIA Conformance Checker</a>: <span style="color:#0097c4;">5.0.3</span></span>
            
        </span>
        </div>
        <style>
        .tool-versions-container, .tool-versions-container * { font-size: 13px !important; }
        .tool-ver-item { display: inline-block; vertical-align: middle; }
        .tool-ver-item + .tool-ver-item::before {
        content: "\B7";
        display: inline-block;
        margin: 0 6px;
        color: #ccc;
        font-weight: bold;
        font-size: 1.4em !important;
        line-height: 1;
        vertical-align: middle;
        position: relative;
        top: -0.1em;
        }
        </style>



            </div>
        ``` 