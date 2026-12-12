# XBRL coverage diagnostic — 2026-12-12

Panel rows today (non-financial, $250m+ debt or liabilities, filed in last 7 months): **2119**

## Score features missing

- coverage: 843
- net_leverage: 811
- altman: 708
- of which net_leverage missing because EBITDA <= 0: 269

## Inputs missing (rows with at least one feature missing)

### interest_expense: 641 rows

Examples: SPIRE ALABAMA INC (0000003146); AMPCO PITTSBURGH CORP (0000006176); ENERPAC TOOL GROUP CORP (0000006955); ARROW ELECTRONICS, INC. (0000007536); ASTRONICS CORP (0000008063); MASTEC INC (0000015615); CATERPILLAR INC (0000018230); COLGATE PALMOLIVE CO (0000021665)

Tags these companies do report (recent facts), most common first:

- `InterestPaidNet`: 485
- `InterestExpenseNonoperating`: 220
- `FinanceLeaseInterestExpense`: 179
- `InterestExpenseDebt`: 126
- `UnrecognizedTaxBenefitsIncomeTaxPenaltiesAndInterestExpense`: 101
- `InterestExpense`: 36
- `InterestExpenseDebtExcludingAmortization`: 32
- `IncomeTaxExaminationPenaltiesAndInterestExpense`: 30
- `InterestPaid`: 25
- `InterestExpenseOther`: 25
- `InterestExpenseOperating`: 24
- `InterestPaidCapitalized`: 17
- `InterestExpenseBorrowings`: 13
- `InterestExpenseLongTermDebt`: 5
- `FinancingInterestExpense`: 4
- `IncomeTaxExaminationInterestExpense`: 4
- `IncomeLossFromContinuingOperationsBeforeInterestExpenseInterestIncomeIncomeTaxesExtraordinaryItemsNoncontrollingInterestsNet`: 3
- `InterestExpenseShortTermBorrowings`: 2
- `DividendsAndInterestPaid`: 2
- `InterestExpenseTimeDepositsLessThan100000`: 1
- `InterestExpenseDeposits`: 1
- `InterestExpenseDemandDepositAccounts`: 1
- `InterestExpenseSavingsDeposits`: 1
- `InterestExpenseOnPrepetitionLiabilitiesRecognizedInStatementOfOperations`: 1
- `InterestExpenseInterestBearingLiability`: 1

### depreciation_amortization: 442 rows

Examples: ADVANCED MICRO DEVICES INC (0000002488); SPIRE ALABAMA INC (0000003146); Matson, Inc. (0000003453); APPLIED MATERIALS INC /DE (0000006951); AVNET INC (0000008858); FLANIGANS ENTERPRISES INC (0000012040); NSTAR ELECTRIC CO (0000013372); CALERES INC (0000014707)

Tags these companies do report (recent facts), most common first:

- `AccumulatedDepreciationDepletionAndAmortizationPropertyPlantAndEquipment`: 189
- `AmortizationOfFinancingCosts`: 189
- `Depreciation`: 177
- `AmortizationOfIntangibleAssets`: 169
- `FiniteLivedIntangibleAssetsAccumulatedAmortization`: 159
- `FiniteLivedIntangibleAssetsAmortizationExpenseNextTwelveMonths`: 130
- `FiniteLivedIntangibleAssetsAmortizationExpenseYearTwo`: 129
- `FiniteLivedIntangibleAssetsAmortizationExpenseYearThree`: 128
- `FiniteLivedIntangibleAssetsAmortizationExpenseYearFour`: 126
- `FiniteLivedIntangibleAssetsAmortizationExpenseYearFive`: 117
- `AccretionAmortizationOfDiscountsAndPremiumsInvestments`: 105
- `TaxBasisOfInvestmentsGrossUnrealizedDepreciation`: 104
- `DepreciationAndAmortization`: 97
- `DepreciationDepletionAndAmortization`: 93
- `TaxBasisOfInvestmentsUnrealizedAppreciationDepreciationNet`: 93
- `FiniteLivedIntangibleAssetsAmortizationExpenseAfterYearFive`: 87
- `FiniteLivedIntangibleAssetsAmortizationExpenseRemainderOfFiscalYear`: 80
- `FinanceLeaseRightOfUseAssetAmortization`: 78
- `InvestmentCompanyDistributableEarningsLossAccumulatedAppreciationDepreciation`: 78
- `AmortizationOfFinancingCostsAndDiscounts`: 71
- `OperatingLeaseRightOfUseAssetAmortizationExpense`: 60
- `AmortizationOfDebtDiscountPremium`: 58
- `PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization`: 42
- `AdjustmentForAmortization`: 40
- `PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAccumulatedDepreciationAndAmortization`: 36

### liabilities: 343 rows

Examples: ABBOTT LABORATORIES (0000001800); ADVANCED MICRO DEVICES INC (0000002488); SPIRE ALABAMA INC (0000003146); Matson, Inc. (0000003453); American Airlines Group Inc. (0000006201); ANALOG DEVICES INC (0000006281); APOGEE ENTERPRISES, INC. (0000006845); Archer-Daniels-Midland Co (0000007084)

Tags these companies do report (recent facts), most common first:

- `LiabilitiesAndStockholdersEquity`: 341
- `LiabilitiesCurrent`: 341
- `LiabilitiesNoncurrent`: 112
- `LiabilitiesOfDisposalGroupIncludingDiscontinuedOperationCurrent`: 52
- `LiabilitiesFairValueDisclosure`: 43
- `LiabilitiesOtherThanLongtermDebtNoncurrent`: 35
- `LiabilitiesOfDisposalGroupIncludingDiscontinuedOperationNoncurrent`: 30
- `LiabilitiesOfDisposalGroupIncludingDiscontinuedOperation`: 12
- `LiabilitiesAssumed1`: 5
- `LiabilitiesFairValueAdjustment`: 1
- `LiabilitiesSubjectToCompromise`: 1

### operating_income: 336 rows

Examples: AAR CORP (0000001750); SPIRE ALABAMA INC (0000003146); Archer-Daniels-Midland Co (0000007084); AUTOMATIC DATA PROCESSING INC (0000008670); Avery Dennison Corp (0000008818); NSTAR ELECTRIC CO (0000013372); BRISTOL MYERS SQUIBB CO (0000014272); CAPITAL SOUTHWEST CORP (0000017313)

Tags these companies do report (recent facts), most common first:

- `IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest`: 168
- `Revenues`: 142
- `OperatingExpenses`: 102
- `CostsAndExpenses`: 77
- `OperatingIncomeLoss`: 76
- `IncomeLossFromContinuingOperationsBeforeIncomeTaxesDomestic`: 74
- `IncomeLossFromContinuingOperationsBeforeIncomeTaxesForeign`: 70
- `OperatingCostsAndExpenses`: 31
- `OtherOperatingIncomeExpenseNet`: 26
- `CostOfRevenue`: 23
- `IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments`: 22
- `IncreaseDecreaseInDeferredRevenue`: 13
- `DeferredRevenue`: 12
- `UtilitiesOperatingExpenseMaintenanceOperationsAndOtherCostsAndExpenses`: 11
- `RegulatedAndUnregulatedOperatingRevenue`: 11
- `UnregulatedOperatingRevenue`: 9
- `BusinessAcquisitionsProFormaRevenue`: 7
- `OtherCostOfOperatingRevenue`: 5
- `RegulatedOperatingRevenue`: 4
- `OtherOperatingIncome`: 4
- `SalesTypeLeaseRevenue`: 4
- `IncomeLossFromContinuingOperationsBeforeInterestExpenseInterestIncomeIncomeTaxesExtraordinaryItemsNoncontrollingInterestsNet`: 4
- `DisposalGroupIncludingDiscontinuedOperationRevenue`: 3
- `NoninterestIncomeOtherOperatingIncome`: 1
- `PropertyManagementFeeRevenue`: 1

### liabilities_current: 196 rows

Examples: U-Haul Holding Co /NV/ (0000004457); CAPITAL SOUTHWEST CORP (0000017313); GATX CORP (0000040211); HERTZ CORP (0000047129); TRINITY INDUSTRIES INC (0000099780); TEXTRON INC (0000217346); DEERE & CO (0000315189); HOVNANIAN ENTERPRISES INC (0000357294)

Tags these companies do report (recent facts), most common first:

- `AccountsPayableAndAccruedLiabilitiesCurrentAndNoncurrent`: 51
- `OtherAccruedLiabilitiesCurrentAndNoncurrent`: 30
- `AccruedLiabilitiesCurrentAndNoncurrent`: 20
- `EmployeeRelatedLiabilitiesCurrentAndNoncurrent`: 14
- `AccountsPayableAndOtherAccruedLiabilitiesCurrent`: 9
- `AccruedLiabilitiesCurrent`: 4
- `PensionAndOtherPostretirementDefinedBenefitPlansLiabilitiesCurrentAndNoncurrent`: 3
- `PensionAndOtherPostretirementAndPostemploymentBenefitPlansLiabilitiesCurrentAndNoncurrent`: 1
- `SettlementLiabilitiesCurrent`: 1
- `AccountsPayableAndAccruedLiabilitiesCurrent`: 1
- `DerivativeLiabilitiesCurrent`: 1
- `OtherLiabilitiesCurrent`: 1

### assets_current: 195 rows

Examples: U-Haul Holding Co /NV/ (0000004457); CAPITAL SOUTHWEST CORP (0000017313); GATX CORP (0000040211); HERTZ CORP (0000047129); TRINITY INDUSTRIES INC (0000099780); TEXTRON INC (0000217346); DEERE & CO (0000315189); HOVNANIAN ENTERPRISES INC (0000357294)

Tags these companies do report (recent facts), most common first:

- `PrepaidExpenseAndOtherAssetsCurrent`: 3
- `SettlementAssetsCurrent`: 1
- `IncreaseDecreaseInIntangibleAssetsCurrent`: 1
- `HedgingAssetsCurrent`: 1
- `DerivativeAssetsCurrent`: 1

### retained_earnings: 63 rows

Examples: DIODES INC /DEL/ (0000029002); MISSISSIPPI POWER CO (0000066904); SYSCO CORP (0000096021); NEW ENGLAND REALTY ASSOCIATES LIMITED PARTNERSHIP (0000746514); OGLETHORPE POWER CORP (0000788816); ICAHN ENTERPRISES L.P. (0000813762); FRP HOLDINGS, INC. (0000844059); OLD DOMINION ELECTRIC COOPERATIVE (0000885568)

Tags these companies do report (recent facts), most common first:

- `RetainedEarningsUnappropriated`: 4
- `RetainedEarningsAppropriated`: 2
- `StatutoryAccountingPracticesRetainedEarningsNotAvailableForDividends`: 1

### stockholders_equity: 42 rows

Examples: NEW ENGLAND REALTY ASSOCIATES LIMITED PARTNERSHIP (0000746514); OGLETHORPE POWER CORP (0000788816); OLD DOMINION ELECTRIC COOPERATIVE (0000885568); FERRELLGAS PARTNERS L P (0000922358); TIAA REAL ESTATE ACCOUNT (0000946155); SUBURBAN PROPANE PARTNERS LP (0001005210); GENESIS ENERGY LP (0001022321); ENTERPRISE PRODUCTS PARTNERS L.P. (0001061219)

Tags these companies do report (recent facts), most common first:

- `LiabilitiesAndStockholdersEquity`: 38
- `PartnersCapitalAccountDistributions`: 20
- `PartnersCapital`: 20
- `PartnersCapitalIncludingPortionAttributableToNoncontrollingInterest`: 16
- `PartnersCapitalAccountUnitBasedCompensation`: 13
- `LimitedPartnersCapitalAccount`: 13
- `MembersEquity`: 12
- `GeneralPartnersCapitalAccount`: 10
- `PartnersCapitalAttributableToNoncontrollingInterest`: 9
- `PartnersCapitalAccountContributions`: 8
- `PartnersCapitalAccountTreasuryUnitsPurchases`: 7
- `PartnersCapitalOther`: 7
- `PartnersCapitalAccountAcquisitions`: 7
- `LimitedPartnersCapitalAccountDistributionAmount`: 6
- `PartnersCapitalAccountRedemptions`: 6
- `MembersEquityAttributableToNoncontrollingInterest`: 4
- `PartnersCapitalAccountSaleOfUnits`: 4
- `LimitedLiabilityCompanyLlcMembersEquityIncludingPortionAttributableToNoncontrollingInterest`: 4
- `StockholdersEquityPeriodIncreaseDecrease`: 3
- `PartnersCapitalAccountPublicSaleOfUnits`: 2
- `LimitedLiabilityCompanyLLCMembersEquityUnitBasedCompensation`: 2
- `GeneralPartnersCapitalAccountDistributionAmount`: 1
- `PreferredUnitsPreferredPartnersCapitalAccounts`: 1
- `PartnersCapitalAccountReturnOfCapital`: 1
- `PartnersCapitalAccountPublicSaleOfUnitsNetOfOfferingCosts`: 1
