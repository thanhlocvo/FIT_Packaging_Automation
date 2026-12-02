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
   6.  Rezip the package
