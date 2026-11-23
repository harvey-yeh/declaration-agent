"""Actual completed self-play observations; winning-game occurrence is not a forced-win proof."""
EVIDENCE_VERSION='v1.8.0'
EVIDENCE=[{'fingerprint': '8b44b6dad33d8cac6e7a89640fa81acfcd184e97e603cae38208bc3cc61b29ac',
  'requirements': {'D3': 1, 'D8': 1},
  'steps': [{'base': 'D8', 'type': 'summon'}, {'base': 'D3', 'type': 'play'}, {'base': 'DQ', 'type': 'set'}],
  'uses': 2,
  'wins': 1},
 {'fingerprint': 'a08edfe413eed674aa04ddbb74fe004890e37b23733e93961b8bc2e14b04d435',
  'requirements': {'D3': 1, 'D8': 1},
  'steps': [{'base': 'D8', 'type': 'summon'}, {'base': 'D3', 'type': 'play'}],
  'uses': 2,
  'wins': 1},
 {'fingerprint': '003fb6533d264fffd8c2e21a807897210d34c1e30cdc644fd9afe407ae0efadb',
  'requirements': {'CQ': 1, 'HA': 1, 'S3': 1},
  'steps': [{'base': 'HA', 'type': 'set'},
            {'base': 'CQ', 'category': 'monster', 'target_base': 'HA', 'target_own': True, 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'HA', 'target_own': True, 'type': 'play'},
            {'base': 'H8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '00689a95e6595d2e9fda44209d4acfe63e68a3620b48a02ff62de84a718e203c',
  'requirements': {'C2': 1, 'D8': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'D4', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D8', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'CK', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '028484d90f08fede67c2f34d09aca47625335abac384a1e080d51b03731b7ae9',
  'requirements': {'C2': 1, 'H5': 1, 'S7': 1},
  'steps': [{'base': 'S7', 'type': 'summon'},
            {'base': 'C2', 'cost_count': 2, 'type': 'play'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0363e3b18574c25847022a315c186d41eacf6a1e8ede376cf8e972dc1b8d364d',
  'requirements': {'D6': 1, 'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '04861b87928a1229516fa168f2e88c6301c1c146285ebbb5c9e6da3ce5a3c44e',
  'requirements': {'C9': 1, 'D3': 1, 'H6': 1},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C9', 'target_own': True, 'type': 'play'},
            {'base': 'C9', 'target_base': 'D9', 'target_own': False, 'type': 'attack'},
            {'base': 'C4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'H6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '06e0b54b0f1e6b37744ce41871f76d14050f5697e3cec5884c6c96e728ffeeb8',
  'requirements': {'D3': 1, 'H6': 1, 'H8': 1},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'D4', 'target_base': 'H6', 'target_own': True, 'type': 'play'},
            {'base': 'H8', 'target_base': 'S7', 'target_own': False, 'type': 'attack'},
            {'base': 'H6', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0a5ecd4600c45d82913d3753e9357316a53034ed688f61b5484ce0bca2914017',
  'requirements': {'D5': 1, 'S2': 1},
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0b42127ec50d155401e62c3c81ec297daf8d17367d3871f32ac50960b015c242',
  'requirements': {'C10': 1, 'CA': 1, 'SK': 1},
  'steps': [{'base': 'SK', 'type': 'set'},
            {'base': 'C10', 'target_base': 'D6', 'target_own': False, 'type': 'attack'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'CA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0bba363a81696070380dd7eeb67615d7823ad3225ae36b40490e43b8188d2f17',
  'requirements': {'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0e1bcc72c57cdb3c721df3b061f52d9a09b5d5d93b90e90f52e061d5fa7f4231',
  'requirements': {'C8': 1, 'H3': 1},
  'steps': [{'base': 'C8', 'type': 'summon'}, {'base': 'H3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0e23d002614bb9f1bc0dc2b9e2cec4a33058bc165300b375f1250149311ae476',
  'requirements': {'C9': 1, 'DJ': 1, 'S2': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'},
            {'base': 'C9', 'type': 'attack'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'D2', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0e5d63473e56f19ab3892c31bad3944b100a6111b6b0826aeb5acdd6a6fd7c55',
  'requirements': {'H6': 1, 'H7': 1, 'S3': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'arrival': 'front', 'base': 'S3', 'result': 'H9', 'type': 'play'},
            {'base': 'H6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0e6f327bc2f7bcc865092e59a7e2e04552985a9056b56d30e755a748d1ff27af',
  'requirements': {'C2': 1, 'D8': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'D4', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D8', 'target_base': 'C7', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0f503caf41cba175835095e8be1c749582d9e05bf3aa75ca9bf329923257bcaa',
  'requirements': {'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'}, {'base': 'D3', 'type': 'play'}, {'base': 'DJ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0f60c368ebf31e3854615c2e3b0f45b69eef8208e176c43a3f1574cd74cf813f',
  'requirements': {'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '10ec2995fbea96b27a5c16e2d1eaf4e62fc1715366b950b2a363f941c4539665',
  'requirements': {'C9': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '122fe857554b3185e0dfd6738713cf68f31d48878b231fee4a47353d29f4b821',
  'requirements': {'C4': 1, 'D5': 1},
  'steps': [{'base': 'C4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'D8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '18b78e4a9a2343570ef4a7444637233c9822c9e23e41998760e4f30a6bbe8f4a',
  'requirements': {'CK': 1, 'D5': 1, 'H3': 1, 'S8': 1},
  'steps': [{'base': 'S8', 'type': 'summon'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'S8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'CK', 'type': 'play'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'C4', 'target_base': 'S7', 'target_own': False, 'type': 'play'},
            {'base': 'S7', 'target_base': 'S6', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1cc7381999e4b9de4dd1b00d2b19dc22c04c3354e9ee8265429029614743f244',
  'requirements': {'D2': 1, 'D8': 1, 'DQ': 1},
  'steps': [{'base': 'DQ', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1ecc0be64e7c1dd14f520b226c9768409c8dcefd816431775220815d5d4e7514',
  'requirements': {'D6': 1, 'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'attack'},
            {'base': 'CJ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1f0f5739295ab876084bb05bbcffe4869c8af67f9aa56ca44ac31fe180bcb019',
  'requirements': {'C10': 1, 'C6': 1, 'C8': 1, 'D2': 1, 'H4': 1},
  'steps': [{'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C8', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'C10', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2011ce13d917d16ea1c0b72f60959a3b08a11fad702c2092fe2e46462c0a5bd8',
  'requirements': {'C10': 1, 'C7': 1, 'H4': 1, 'H8': 1},
  'steps': [{'base': 'C7', 'target_base': 'D6', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H8', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D9', 'target_own': False, 'type': 'attack'},
            {'base': 'H8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '219705ea6007b19c64e15e16ca028e733b359bfe24a2663fe813bd64e31c67ff',
  'requirements': {'C2': 1, 'S7': 1},
  'steps': [{'base': 'S7', 'type': 'summon'},
            {'base': 'C2', 'cost_count': 2, 'type': 'play'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '21a50066340be9026e0210245fd84421c90e8b6ba8e11c691be59dc079436a73',
  'requirements': {'C10': 1, 'H4': 1},
  'steps': [{'base': 'H4', 'type': 'play'},
            {'base': 'C10', 'target_base': 'S7', 'target_own': False, 'type': 'attack'},
            {'base': 'C10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2206a7060e4a9410a5ae38f831400de724fd31be70ecfe995c3a158e6c27e8cd',
  'requirements': {'C7': 1, 'H5': 1, 'S2': 1},
  'steps': [{'base': 'C7', 'type': 'summon'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '250f10602bb25043375a5e1e1a9c06a4c9fa2972ff07771368debe99167f0e03',
  'requirements': {'D6': 1, 'HA': 1},
  'steps': [{'base': 'D6', 'type': 'summon'}, {'base': 'HA', 'cost_count': 1, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2535895ffd2f728aae541e05b1b4369b185407ba6ac4112dc53205cf5fd39644',
  'requirements': {'D2': 1, 'D5': 1, 'D8': 1, 'DQ': 1},
  'steps': [{'base': 'DQ', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'D8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '281be3d4cab909fbe71733c363366205b311517f5d06a2cc2e705522826d12e4',
  'requirements': {'D8': 1, 'HQ': 1, 'S8': 1},
  'steps': [{'base': 'D8', 'type': 'summon'}, {'base': 'HQ', 'type': 'play'}, {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '294dd31379d7954c1b794ee3337b72fe7013139ca869820d26ae239b7e6f7f64',
  'requirements': {'D8': 1, 'HQ': 1, 'S8': 1},
  'steps': [{'base': 'D8', 'type': 'summon'},
            {'base': 'HQ', 'type': 'play'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'D8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2b95cf83ff99f8d7eef6e04f9e26e23812d877e219e00f2adae2b734540845b6',
  'requirements': {'C2': 1, 'S7': 1},
  'steps': [{'base': 'S7', 'type': 'summon'}, {'base': 'C2', 'cost_count': 2, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2c18d54ff5c1cae281b4c10a9d586d148bbc4a2013d3613064a21780ae321e54',
  'requirements': {'C10': 1, 'CA': 1, 'CK': 1},
  'steps': [{'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'CK', 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'H8', 'type': 'summon'},
            {'base': 'H4', 'target_base': 'D8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2da360a897f891d75c29e23813e4b6814f311047cbf146d7fcc5cb6f998dfda3',
  'requirements': {'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2e335a783f7034d361cf33d1624ae0d5b6b08e706ada9b989a0bd1d7efa7ebda',
  'requirements': {'C7': 1, 'D4': 1, 'D7': 1, 'DK': 1},
  'steps': [{'base': 'D4', 'type': 'play'},
            {'base': 'DK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'C7', 'type': 'attack'},
            {'base': 'D7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2f6a4a2cc933b97c2d18935b73b856fd9f716975eb2cb24ff34d4e697aa41a4c',
  'requirements': {'CQ': 1, 'S3': 1},
  'steps': [{'base': 'CQ', 'suit': 'H', 'target_base': 'C9', 'target_own': True, 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'C9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2fe75bda76056d351949b25e14e51a2fd1344c945c5f01e61d1c71d406d852ca',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1, 'S2': 1, 'SQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'SQ', 'type': 'set'},
            {'base': 'S2', 'type': 'set'},
            {'base': 'SQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '306fc014ed1050265d8a4d065bea6c0ec007269b7505704051a846500c362858',
  'requirements': {'C10': 1, 'CK': 1},
  'steps': [{'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'CK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '30b2dc3194fd9a07a5108a5b02eb0922e967164075b24101c98030f95ddc37af',
  'requirements': {'H4': 1, 'H7': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3215e59ec82c2c9a368e6184c84c6e25de75db2d93bb73a97e78e35fe2a97395',
  'requirements': {'C6': 1, 'C8': 1, 'DA': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'H8', 'target_own': False, 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '324032a42851b22f8998bf1a1f03ae7a824d9bc264e7a8ff85686601b64c07a7',
  'requirements': {'C10': 1, 'C6': 1, 'C8': 1, 'D2': 1, 'H4': 1},
  'steps': [{'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C8', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'H8', 'target_own': False, 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '32ddbdfd18b17fbc567ced0d3fffa89fd8ea7cb1fd81befac0ec8bf5c5ef7002',
  'requirements': {'C2': 1, 'C8': 1, 'HK': 1, 'S3': 1, 'S4': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'C8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'set'},
            {'base': 'C2', 'type': 'set'},
            {'base': 'S3', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '32e1de2ddde7608b9b16c6414d34d14b07760fd1bcc60fbd5e15519028e47c0e',
  'requirements': {'C5': 1, 'C7': 1, 'D5': 1, 'D7': 1, 'H3': 1},
  'steps': [{'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'mode': '', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C7', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'HJ', 'type': 'set'},
            {'base': 'D7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '32ed99cc741e3477de9d7b2353a51e333402bc9133a3114d7d4d2bc832ab1358',
  'requirements': {'H4': 1, 'H7': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '358011979fb42a5243860e17da332bdb2922ac56730797c00cf3268ec77967d1',
  'requirements': {'C10': 1, 'D2': 1, 'D7': 1, 'H2': 1, 'H4': 1, 'HQ': 1},
  'steps': [{'base': 'D7', 'type': 'summon'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H2', 'target_base': 'C10', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3782380953d2934b225c6d295abb54f7620bc7373e496dc5ce1d16e9d25308a6',
  'requirements': {'C8': 1, 'D2': 1},
  'steps': [{'base': 'C8', 'target_base': 'H8', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '385cadccdd967030ebbeac8c187773ac7d3ab588b517e0e111f41ca46e7e9fb5',
  'requirements': {'D6': 1, 'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '386707e0ffb8764340b1a5ed88ac1cf34336b654e9fba76f930d565e62d90425',
  'requirements': {'C9': 1, 'DJ': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'},
            {'base': 'C9', 'type': 'attack'},
            {'base': 'DJ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '38a461057af3e89e905f39c94a27f87ebb01a1567e21e9d0001d2ac4c42da187',
  'requirements': {'C9': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'},
            {'base': 'C9', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3b91c4d560cb3d51fb5cce8b3564db0ab94ec447788da88b5dcf7ab51ddbf5c1',
  'requirements': {'D2': 1, 'HK': 1},
  'steps': [{'base': 'HK', 'type': 'set'}, {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3b952e302a4fb6517ec5e14f72b198793ec14c22228c834ecdb0e0723a3b0ae0',
  'requirements': {'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'}, {'base': 'D3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3cc2bbc5e6a4705ba6390d2081c57466be9145f273bd4d67b07d75e36c332467',
  'requirements': {'C2': 1, 'C8': 1, 'HK': 1, 'S4': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'C8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'set'},
            {'base': 'C2', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3f309eca0ebccd0db1f4eb8d57e7efa58c100fe1febc359f5b54d576358e990f',
  'requirements': {'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'}, {'base': 'S7', 'type': 'summon'}, {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '408f86f49a603ad184e97a5128d88758ecacdddd215b1a87d5a10884fa423b72',
  'requirements': {'D5': 1, 'H3': 1, 'S8': 1},
  'steps': [{'base': 'S8', 'type': 'summon'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'S8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '46cd83bcd0fb78b95ceafd90ded944ea0db866610624a5fba90cc6ca3e6c4340',
  'requirements': {'D2': 1, 'H4': 1},
  'steps': [{'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '476baff96ef17b21d65ea213ec3e5e71f2260e95b436416ed43b99e55865badb',
  'requirements': {'C4': 1, 'C8': 1, 'CA': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'S4', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'SA', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4a1be93a2d6a4c4b8c1fbdc1bee59d2ca9d2090eec78fd3b66a9e534b604cbe1',
  'requirements': {'DJ': 1, 'HK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'}, {'base': 'HK', 'target_base': 'CJ', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4aaa0a9fc561ff4b8017a927eda6b350fe09d39b17c671421e8678f44ebaef96',
  'requirements': {'C10': 1, 'C6': 1, 'C8': 1, 'D2': 1, 'H4': 1},
  'steps': [{'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C8', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'H8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4b3f82391003f2a91b146cf562474697f288dbc26e33cd02e6f14d22e2a65fe3',
  'requirements': {'C10': 1, 'D7': 1, 'H4': 1},
  'steps': [{'base': 'D7', 'type': 'summon'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C7', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4b6e05ada011208ef285cdb9fb7a7cc04e71e73db95147b603f5c3542d310be2',
  'requirements': {'C4': 1, 'C8': 1, 'CA': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'S4', 'type': 'set'},
            {'base': 'CA', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4d8e77ba1bf5b741079490c25deb1828ada2b4c63de58857dfe6fa4478759ceb',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'DQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4e4d8f1f3a4075e4e91707e681b4783f6c6d85332c1a249cbc197477d68eb629',
  'requirements': {'D3': 1},
  'steps': [{'base': 'D3', 'type': 'play'}, {'base': 'SA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4fd37acf0ccf5ea5fd3e2549c60654b3f1e6a24a1000c1fa9dd1ddd21d76ca29',
  'requirements': {'C8': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'H8', 'target_own': False, 'type': 'play'}, {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '506b5ceab1d3ea854a12767bce8c01d413e691c5196bc6dd56503ad4b948057a',
  'requirements': {'C10': 1, 'CA': 1, 'SK': 1},
  'steps': [{'base': 'SK', 'type': 'set'},
            {'base': 'C10', 'target_base': 'D6', 'target_own': False, 'type': 'attack'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'C7', 'type': 'summon'},
            {'base': 'HQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '538f4a401a862fdac01825f02a58180bf0783e59590ae5d0a8f75f1f9dd1cf91',
  'requirements': {'C9': 1, 'D7': 1, 'H8': 1, 'HQ': 1, 'S7': 1},
  'steps': [{'base': 'D7', 'target_base': 'C6', 'target_own': False, 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'},
            {'base': 'H8', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'HQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5542669d1fb67d71a3cd876c305298b02c2a4c766b25bed91703c985e2dc3840',
  'requirements': {'C10': 1, 'CJ': 1},
  'steps': [{'base': 'CJ', 'type': 'play'}, {'base': 'C10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '58aae22c3216ef13310875c800138c57e5b28481fe413d5699e89074b59a3341',
  'requirements': {'C10': 1, 'CA': 1, 'CK': 1},
  'steps': [{'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'CK', 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'H8', 'type': 'summon'},
            {'base': 'H4', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'H3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5a303c2d0b8b940c2289c259f2df5c9c92909d2bdc8ffa3d62290ff38e6a1e2c',
  'requirements': {'D6': 1, 'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5a7784b3822b78c42afc436a302ba0dbdcfb10675177bf09698f30768223d812',
  'requirements': {'C8': 1, 'S4': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'C8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5b6b4f731b5b80b2bd0b801fca719e67dce3a9cad530e2759201c99cb34eaf6c',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5c9d9fd35dfcbf24fa19623d1cfa0535fa3c3645f768970afc363e0f47c26acb',
  'requirements': {'C4': 1, 'D5': 1, 'SA': 1},
  'steps': [{'base': 'C4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5d4b5ed50ee34179b296edc7b6f60fbf391823fc36c71393309fc07ee9307599',
  'requirements': {'C5': 1, 'D5': 1},
  'steps': [{'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'mode': '', 'target_base': 'C7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5d683099c32c35295d251cf4b05ff83eb7cc8a1f79b95122430425bf512ae7c4',
  'requirements': {'C4': 1, 'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C4', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5e48dd74411839e08352365a90e45977a271d93c2819091f1abfc22f6c2f135b',
  'requirements': {'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'D8', 'target_own': False, 'type': 'play'}, {'base': 'D8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5f7a9488800c39ae04f04de60fd3646a1596aa508845da6b3c5c541d78a4b4e6',
  'requirements': {'C7': 1, 'D7': 1, 'H5': 1, 'S2': 1},
  'steps': [{'base': 'C7', 'type': 'summon'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D7', 'target_own': True, 'type': 'play'},
            {'base': 'D7', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '619fe94706e781cdf47a034541804ac84c7f62f7b78c6e68aad292e845bae597',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '61e43bc2d9e15c318172511ff0ac075893db4e0ced18e5c98c257b001dcd9bad',
  'requirements': {'C10': 1, 'C7': 1, 'H4': 1},
  'steps': [{'base': 'C7', 'target_base': 'D6', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H8', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D9', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '61ee6fcf77d014244ab530909711802eb9b28528b4935998aa670082e88db6ac',
  'requirements': {'D6': 1, 'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '62ffeeaa4283200b6f879a89db40d082c419f3f8a2ba62404cdf00654a4e3e45',
  'requirements': {'C10': 1, 'D2': 1, 'D7': 1, 'H2': 1, 'H4': 1, 'HQ': 1},
  'steps': [{'base': 'D7', 'type': 'summon'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H2', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'D7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '681757d11e2446e1622a7077b494926938776c11b2c911ff104aea9eab523537',
  'requirements': {'C10': 1, 'C8': 1, 'SK': 1},
  'steps': [{'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '691e1cce710f8ae39855481e9ed1033b3c9b337d896e7555ef521b37ee47ee11',
  'requirements': {'C2': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'D4', 'target_base': 'D8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6dd00cfbb98eb1574f44aaf258a07f282468256179722d0d3ea4284da55ac8ed',
  'requirements': {'CQ': 1, 'HA': 1, 'S3': 1},
  'steps': [{'base': 'HA', 'type': 'set'},
            {'base': 'CQ', 'category': 'monster', 'target_base': 'HA', 'target_own': True, 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'HA', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6f72e031d98b388ffba839f164e0e61995811b18c60ff940471b8ae91860b8db',
  'requirements': {'C9': 1, 'D3': 1, 'H6': 2},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C9', 'target_own': True, 'type': 'play'},
            {'base': 'C9', 'target_base': 'D9', 'target_own': False, 'type': 'attack'},
            {'base': 'C4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'H6', 'type': 'attack'},
            {'base': 'H6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '740eca188a0bc7414ba112888a1cfd2e02f30e13779bdc1f8b4c42ef1f9272c7',
  'requirements': {'CA': 1, 'D2': 1, 'D5': 1, 'D8': 1, 'DQ': 1},
  'steps': [{'base': 'DQ', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'CA', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7525268fd26f5de30d1823713ebe38c3545445de8daa12d9d5423cdf6cfae016',
  'requirements': {'C2': 1, 'DA': 1, 'S4': 1, 'SK': 1},
  'steps': [{'base': 'S4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D8', 'type': 'attack'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'C2', 'type': 'set'},
            {'base': 'SK', 'type': 'set'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7547347a019cb062bf2fd700694f758262d97eaeff1ad9a703b5446356debafb',
  'requirements': {'C4': 1, 'D5': 1, 'SA': 1},
  'steps': [{'base': 'C4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H5', 'mode': 'shield', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'D8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7767e922bfba7246f110d9d6749cdeafdad3bd2f67c47b3f66ecbac8d26b16e5',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1, 'S2': 1, 'SQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'SQ', 'type': 'set'},
            {'base': 'S2', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '77a77c1df6a63a9814024107061f80e43fd24b160074d41ae2e0fbbd0cffb5c2',
  'requirements': {'C5': 1, 'C7': 1, 'D5': 1, 'H3': 1},
  'steps': [{'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'mode': '', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C7', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'HJ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7853b674969a4aef42fe63ad76cd50d0cffec9cf2c5c8f043fde9ea7e39837d8',
  'requirements': {'C5': 1, 'C7': 1, 'D5': 1, 'D7': 1, 'H3': 1},
  'steps': [{'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'mode': '', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C7', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'HJ', 'type': 'set'},
            {'base': 'D7', 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7904a557bae8c1a455be5865c71448f7350b3c7267b66038bf36fc131330ed1b',
  'requirements': {'C7': 1, 'S2': 1},
  'steps': [{'base': 'C7', 'type': 'summon'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '791511f32e341dfc7ad3d9ba1f932adb93d4f79da593b1756ac57a6585dbdc78',
  'requirements': {'D3': 1, 'D8': 1},
  'steps': [{'base': 'D3', 'type': 'play'}, {'base': 'HJ', 'type': 'set'}, {'base': 'D8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7aa10aedcef5133273211d4d11eca62a0abdd958fd25e518c9b30a6d183c818f',
  'requirements': {'C7': 1, 'HA': 1, 'HQ': 1},
  'steps': [{'base': 'C7', 'type': 'summon'},
            {'base': 'HQ', 'type': 'play'},
            {'base': 'HA', 'cost_count': 1, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7ae1e927f89d6d13abd1e94e0f209b11f8d546c6a585be944ee6954e41462e3e',
  'requirements': {'C6': 1, 'C8': 1, 'D2': 1, 'H4': 1},
  'steps': [{'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C8', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C6', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7eda8d85965eeec7c1fbaf3d3ec00ac18a0915709baa7df6c690b94b9e486a1e',
  'requirements': {'C9': 1, 'D2': 1, 'DJ': 1, 'S2': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C8', 'target_own': False, 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'},
            {'base': 'C9', 'type': 'attack'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'D2', 'target_own': True, 'type': 'play'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '80c6ddb1b960603aefd8f7183882ee7f842909b961504ac60b39ec22b3f37299',
  'requirements': {'C10': 1, 'D2': 1, 'D7': 1, 'H4': 1, 'HQ': 1},
  'steps': [{'base': 'D7', 'type': 'summon'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'HQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '810210372b029e57ff747db2fa06eab1faf7b24555578f78031ebe45db33f3ed',
  'requirements': {'C8': 1, 'S4': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'C8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '813f9c309bfd244fc3c50bdd66eebeaff3becf2ed44107187a7b78230a5b5cc4',
  'requirements': {'C4': 1, 'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'D5', 'mode': 'shield', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C4', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '823283be72aaf7dbe29404af7d8fe0d9968c0231e176a0f2dc8156604e6d3abe',
  'requirements': {'C7': 1, 'C8': 1, 'HQ': 1},
  'steps': [{'base': 'C8', 'type': 'attack'},
            {'base': 'C7', 'type': 'summon'},
            {'base': 'C7', 'type': 'attack'},
            {'base': 'HQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '84eaf76bce9a7e3b3a28828b03ee2ba0f0b5d5477222100cf1a288eb5fae3cb8',
  'requirements': {'C2': 1, 'D8': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'D4', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D8', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'CK', 'type': 'set'},
            {'base': 'CK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8a01a6666464722a3472bbba7b23f6b0bc489f7b160344d165790b2a1e5bbfff',
  'requirements': {'C10': 1, 'CQ': 1},
  'steps': [{'base': 'C10', 'target_base': 'H7', 'target_own': False, 'type': 'attack'},
            {'base': 'CQ', 'suit': 'D', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8a7212eb160d199f8a9bfb134225e951c44175b81186e8843241af35ca26fe98',
  'requirements': {'C10': 1, 'H4': 1},
  'steps': [{'base': 'H4', 'type': 'play'},
            {'base': 'C10', 'target_base': 'S7', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8cde2a8b29cc29b9d9721fc65f1461c908008a1bdd9a3882400d07a855efd1a2',
  'requirements': {'C2': 1, 'C4': 1, 'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'D5', 'mode': 'shield', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'S4', 'type': 'set'},
            {'base': 'C2', 'cost_count': 2, 'target_base': 'H3', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8db6efa03df4b0b8acd60ff056915d7adce3e676a5c3421c2f9fb1424614ab24',
  'requirements': {'CJ': 1, 'D7': 1},
  'steps': [{'base': 'D7', 'type': 'summon'}, {'base': 'CJ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8f6b67545a76d3143ee73e05bde8b4948cae79d16991ef0f92cd093f34e5da9f',
  'requirements': {'C2': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'},
            {'base': 'CA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '90c54050596067f2c57165f446faa599861c73588eaea40739615650e77a1123',
  'requirements': {'D3': 1},
  'steps': [{'base': 'D3', 'type': 'play'}, {'base': 'D4', 'target_base': 'H6', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '91c99112f28331335955a0a0d68cab44ff62f025b5d7b0d566d2fb05c26ca3a0',
  'requirements': {'C8': 1, 'D2': 1, 'H4': 1},
  'steps': [{'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C8', 'target_base': 'C8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '93f2c2b01fd0f8419e179bc5fc6f1b5a8785d1f0b2f1987fb7472614b61a3ede',
  'requirements': {'C10': 1, 'CA': 1, 'SK': 1},
  'steps': [{'base': 'SK', 'type': 'set'},
            {'base': 'C10', 'target_base': 'D6', 'target_own': False, 'type': 'attack'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'C7', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9a7385c220761b34b1251a6e96885b7a3cfb6f6d0deafa67a5e0e48557ce9c5f',
  'requirements': {'CK': 1, 'D5': 1, 'H3': 1, 'S8': 1},
  'steps': [{'base': 'S8', 'type': 'summon'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'S8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'CK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9ad6b46fc5b57df1d2793caff96d6fd344c3acee736de08a02f41c51f61b1466',
  'requirements': {'C2': 1, 'C8': 1, 'HK': 1, 'S3': 1, 'S4': 1, 'SQ': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'C8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'set'},
            {'base': 'C2', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'DK', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9bd3dbbaa8fdbf4d69e68a465a338a9723e3822a919df51c04c45d9c67707646',
  'requirements': {'C5': 1, 'C7': 1, 'D5': 1, 'D7': 1, 'H3': 1},
  'steps': [{'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'mode': '', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C7', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'HJ', 'type': 'set'},
            {'base': 'D7', 'type': 'attack'},
            {'base': 'C9', 'type': 'summon'},
            {'base': 'C9', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9c9ac6bd4e052fb5f94242b9e0908afc03688ae95c0776a6d3dcd2aefa224f89',
  'requirements': {'C10': 1, 'C4': 1, 'D8': 1, 'H8': 1, 'SQ': 1},
  'steps': [{'base': 'C10', 'type': 'attack'},
            {'base': 'H8', 'type': 'attack'},
            {'base': 'D8', 'type': 'attack'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'SQ', 'type': 'set'},
            {'base': 'SQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9da65bd0a264e05d0c76e3e56d8cbe8320e29d8a5667c75020e9ceb6d2e011a6',
  'requirements': {'D4': 1, 'DK': 1},
  'steps': [{'base': 'D4', 'type': 'play'},
            {'base': 'DK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9f6b71e52f2bbf85169fb6ee34ded84c7ef41d92391a4144395fef37ee0ca9e0',
  'requirements': {'C4': 1, 'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'D5', 'mode': 'shield', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'S4', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a020015fda678fe0b92c98ce22e764cb0808302b99566a97024e30f617bdada0',
  'requirements': {'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a0bddc5a98226f61c85ff72f27c520ae6a982d27706cec4afe6747a29f96d481',
  'requirements': {'C2': 1, 'DA': 1, 'S4': 1, 'SK': 1},
  'steps': [{'base': 'S4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D8', 'type': 'attack'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'C2', 'type': 'set'},
            {'base': 'SK', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a0caceb00f6fdcf5b38bfb73f7a282370365335d95509e98c0f8d37523029eb2',
  'requirements': {'CQ': 1, 'HA': 1},
  'steps': [{'base': 'HA', 'type': 'set'},
            {'base': 'CQ', 'category': 'monster', 'target_base': 'HA', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a1460198909c9407656644918cf687824b68d1cd1346c29ee0354a631f8c8858',
  'requirements': {'D5': 1, 'S8': 1},
  'steps': [{'base': 'S8', 'type': 'summon'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a363d829c8a98954c36ab55c4b8185641c757d5d4dc6ac3c7b0ddc7d0a34ef2c',
  'requirements': {'D5': 1, 'S8': 1},
  'steps': [{'base': 'S8', 'type': 'summon'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'S8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a383e682a9d3ee3cfc1eccba2d67f6606433724257394c1407dc58725cf6e4bb',
  'requirements': {'D2': 1, 'DQ': 1, 'HK': 1},
  'steps': [{'base': 'HK', 'type': 'set'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'DQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a6814cfc238dcc80b09f5b780d132dbf7397b553b1e0ee2f7b402fbce1dde7db',
  'requirements': {'C2': 1, 'C8': 1, 'HK': 1, 'S3': 1, 'S4': 1, 'SQ': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'C8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'set'},
            {'base': 'C2', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'SQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ad85ad9224a84925d7302fe2515b2eb247f9b2da59c79d7c71d7b91b891d40fc',
  'requirements': {'D4': 1, 'DK': 1},
  'steps': [{'base': 'D4', 'type': 'play'}, {'base': 'DK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'adc848cf0900a68539794ffa66998fbbbf71abf5495ec61e7832532f588bfae4',
  'requirements': {'C9': 1, 'D3': 1},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C9', 'target_own': True, 'type': 'play'},
            {'base': 'C9', 'target_base': 'D9', 'target_own': False, 'type': 'attack'},
            {'base': 'C4', 'target_base': 'C10', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ae90616681babf6ae902c7476ac8cd366c1bbc9e7cea01fbe86da9c86e04cc5a',
  'requirements': {'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'aeac87f2312469ec05a24470ca8b8f53f4c1ca93fa11ff1235c690a72e9cf242',
  'requirements': {'C10': 1, 'CA': 1, 'CK': 1},
  'steps': [{'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'CK', 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'H8', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'aeed28723c2bec6a410e2e84acbcb05abb132b8e16a800f3b58d5d22b53f1431',
  'requirements': {'C7': 1, 'D7': 1, 'H5': 1, 'S2': 1, 'S5': 1},
  'steps': [{'base': 'C7', 'type': 'summon'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D7', 'target_own': True, 'type': 'play'},
            {'base': 'D7', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b034b96882eabe6698d51993d6f6df3c700753d567357d46d8f04ed8c9060baf',
  'requirements': {'C7': 1, 'H4': 1},
  'steps': [{'base': 'C7', 'target_base': 'D6', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b176b2a6cb77fb5db8109a56f5258e1895ba129b4ed43e27051e44f7d42ae5f0',
  'requirements': {'CQ': 1, 'D5': 1, 'HA': 1, 'S3': 1},
  'steps': [{'base': 'HA', 'type': 'set'},
            {'base': 'CQ', 'category': 'monster', 'target_base': 'HA', 'target_own': True, 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'HA', 'target_own': True, 'type': 'play'},
            {'base': 'H8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b81ce3485e66c8765f3c8559dbe3b6701a90f950efca110d77b6ee391dad5c8d',
  'requirements': {'C10': 1, 'D3': 1, 'D8': 1},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'HJ', 'type': 'set'},
            {'base': 'D8', 'type': 'attack'},
            {'base': 'C10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b8e234fe90c149ade060c4529f37028426782bd25b89a161407b7b627a1708ed',
  'requirements': {'D7': 1, 'H4': 1},
  'steps': [{'base': 'D7', 'type': 'summon'}, {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b975f3146ca5685f15516c305180d49fd0dad40203f3996513674e91f7bd148e',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1, 'S2': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'S2', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'bac7dac25f97b964cf8acd8ee314ffdb8bea134ba5ceeaba8cde9ab1412cf50d',
  'requirements': {'D4': 1, 'DK': 1},
  'steps': [{'base': 'D4', 'type': 'play'},
            {'base': 'DK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'baf10fc6baead6db792bd9baf2dbaf3f239492ebf441dca9d1f735e8e7a1d123',
  'requirements': {'C8': 1, 'H3': 1},
  'steps': [{'base': 'C8', 'type': 'summon'}, {'base': 'H3', 'type': 'play'}, {'base': 'D3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'bbe6cea632e87d7433d6a465977b5a8aa0985e71d4e83eaacc9b698de44385e7',
  'requirements': {'C9': 1, 'D3': 1, 'H6': 2},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C9', 'target_own': True, 'type': 'play'},
            {'base': 'C9', 'target_base': 'D9', 'target_own': False, 'type': 'attack'},
            {'base': 'C4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'H6', 'type': 'attack'},
            {'base': 'H6', 'type': 'attack'},
            {'base': 'C10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c163b80550e8b37563073d2cdab04e457b6509425bec1b7c6cc85567a1fe4b3c',
  'requirements': {'C2': 1, 'D8': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'D4', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c210ec94653040ab3dfdc315e486cf62c491cddf562a19cd7314a3cf4b10be4e',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1, 'SQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'SQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c3dbbf59bb6fbd483d65671e5d434dbb682f7861a438642d4948943e9e56f17e',
  'requirements': {'C2': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'D4', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c3fc698cf9d6df88b0829bbe27d2932f7bac222c74aaed412e176c19d7782300',
  'requirements': {'C9': 1, 'D3': 1},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C9', 'target_own': True, 'type': 'play'},
            {'base': 'C9', 'target_base': 'D9', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c444b3c5178c01fa3d01e6f42ee8ae31a754a372511fb8cb1c71ae7db2b5ea55',
  'requirements': {'C2': 1, 'S2': 1},
  'steps': [{'base': 'C2', 'cost_count': 2, 'target_base': 'S2', 'target_own': True, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c4dbe1d1b064a13bf88b80bf7e036bba3f680aab92c057ae876c15e5792e68e4',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1, 'S2': 1, 'SQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'SQ', 'type': 'set'},
            {'base': 'S2', 'type': 'set'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'CQ', 'category': 'monster', 'target_base': 'HQ', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c4f2222f21e1e6e055d12bc4d7acf8fa60eaf09bc1e675c1a57be4099607ebdd',
  'requirements': {'C2': 1, 'DA': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D8', 'type': 'attack'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'C2', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c57871f59d5cbd598f73c80a06f2ef41b5532891f040a0a166931ab7e1c08a3a',
  'requirements': {'D3': 1},
  'steps': [{'base': 'D3', 'type': 'play'}, {'base': 'HJ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c8a55fd18e7e8385d02b03aa32bfbf7378453864611a126cacd52b00868e9fdb',
  'requirements': {'D6': 1, 'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c9ba7eabc3019279bae43379b0394dc502fdf0f0ede4f176dc6eb872576c8e1c',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1, 'S2': 1, 'SQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'S2', 'type': 'set'},
            {'base': 'SQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cd135909c7e820e81da884f15de2a89dcd448ba214056ef9b7746a2fbddd702e',
  'requirements': {'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'D5', 'mode': 'shield', 'target_base': 'C8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cdfe04f50f9532f7f14df6a3cbf846f11778ee9978e8134eb1cb8182df64ef7b',
  'requirements': {'C4': 1, 'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'S4', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cfe54d3fc705d24582cd77054968ab4bb213eb1477dd37c63bffe618e4dc2430',
  'requirements': {'C8': 1, 'D5': 1, 'H4': 1, 'S2': 1},
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd0202809b086f599cb7e70228c2c2995e19a7c2c436c9d4160ede92d37cac8f3',
  'requirements': {'C5': 1, 'C7': 1, 'D5': 1},
  'steps': [{'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'mode': '', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C7', 'target_base': 'D8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd0bdfa12d6530f200f061f0bffae373c1f3bf2b7c9141306d11eac5e05dcca14',
  'requirements': {'C10': 1, 'D2': 1, 'D7': 1, 'H4': 1},
  'steps': [{'base': 'D7', 'type': 'summon'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd354c7f2dec23a3434750e847e81a38cdc59a06fb910c8ac49d1ffa78e1ecc58',
  'requirements': {'CK': 1, 'D5': 1, 'H3': 1, 'S8': 1},
  'steps': [{'base': 'S8', 'type': 'summon'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'S8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'CK', 'type': 'play'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'C4', 'target_base': 'S7', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd3b24a4241a170c9837ed4653560fadcbf1427e6e9ba9d64e7b429730a365e49',
  'requirements': {'D3': 1},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H4', 'target_base': 'C9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd403b4bdce1d12eb8070612026ad04aea79aec268dc83bac14dff23941bb12f0',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd404c64a9610b980aef0d726277e9db9c345b0f57cccb5ce40f59eca1563b477',
  'requirements': {'DQ': 1, 'H4': 1, 'H7': 1, 'HQ': 1, 'S2': 1, 'SQ': 1},
  'steps': [{'base': 'H7', 'type': 'summon'},
            {'base': 'H7', 'target_base': 'C7', 'target_own': False, 'type': 'attack'},
            {'base': 'H4', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'type': 'attack'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'HQ', 'type': 'set'},
            {'base': 'S2', 'type': 'set'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'CQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd60b6461185fe5d350996c5a8ea1d258ac534f4cde45472162d69fb5f8b00057',
  'requirements': {'D2': 1, 'DQ': 1, 'H7': 1, 'HK': 1},
  'steps': [{'base': 'HK', 'type': 'set'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'},
            {'base': 'DQ', 'type': 'set'},
            {'base': 'H7', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd7bb9db0ab2635b6d2d23f7a91eb8cc3382b026b0d528162060c2a3c965105f4',
  'requirements': {'C7': 1, 'HQ': 1},
  'steps': [{'base': 'C7', 'type': 'summon'}, {'base': 'HQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'da440a2b494aca9a4dd7207e6eda7b3fa1592879b272b003cfc9b5bb06a3f9c1',
  'requirements': {'C2': 1, 'C4': 1, 'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'D5', 'mode': 'shield', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'S4', 'type': 'set'},
            {'base': 'C2', 'cost_count': 2, 'target_base': 'H3', 'target_own': True, 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'DQ', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'da957a92280282f2f459955caacf45d91a69149dea06a98c48a5ba57e4d2563c',
  'requirements': {'CJ': 1, 'D4': 1, 'D7': 1},
  'steps': [{'base': 'D7', 'type': 'summon'}, {'base': 'CJ', 'type': 'play'}, {'base': 'D4', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'dd2f6e517120f2707e4a0108d4f5df1a309c3dee1d207d466ea747a9659bb778',
  'requirements': {'C7': 1, 'C8': 1, 'D5': 1, 'H4': 1, 'S2': 1},
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'dd4c851365959104e690c82682c096245efd05073ed1bb20c244f3354ce18f71',
  'requirements': {'C5': 1, 'C7': 1, 'D5': 1, 'H3': 1},
  'steps': [{'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'mode': '', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'C7', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'df6737664abfb5e11a9744fcea5aed1ef139216e123af80444fe6adb46f7e263',
  'requirements': {'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e154ac4267ac413e5bb9eca115d352adcdf58cc4caa875bdcc9166014d54e50f',
  'requirements': {'C7': 1, 'D7': 1, 'H5': 1, 'S2': 1, 'S5': 1},
  'steps': [{'base': 'C7', 'type': 'summon'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D7', 'target_own': True, 'type': 'play'},
            {'base': 'D7', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'D7', 'target_base': 'C8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e22fc5f214cd9d9967950ded1ff2b7655e65e8cab92d25da4fba6a2ecfca32bd',
  'requirements': {'D5': 1, 'H4': 1, 'S2': 1},
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'C7', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'C8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e986e8278b4644b4c185d08197badf3712efe8c72e36d4a1ba667a603120adec',
  'requirements': {'C10': 1, 'CA': 1, 'CK': 1},
  'steps': [{'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'CK', 'type': 'play'},
            {'base': 'CA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'eb12e6eb4c6932f7d7c58932049141c6ebaf579d9bc6c547362ef12c7e2e82c8',
  'requirements': {'C8': 1, 'DJ': 1, 'HK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'HK', 'target_base': 'CJ', 'target_own': False, 'type': 'play'},
            {'base': 'C8', 'target_base': 'H7', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ebac028725a0cdcda0b72f26de46a7ec02fedfbae5a25844d4f9ba8c19705d3f',
  'requirements': {'C8': 1, 'HK': 1, 'S4': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'C8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'S4', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D8', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ec56ceb1e739caf1d00b769cae828f3d9abe1fb6697e4670d0a38968dd81d002',
  'requirements': {'D8': 1, 'HQ': 1},
  'steps': [{'base': 'D8', 'type': 'summon'}, {'base': 'HQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ed51c6bf66ad0bb56ab8eeb0d78f2c071c0b885543e7d0542ae096bc24ed8063',
  'requirements': {'C7': 1, 'D4': 1, 'DK': 1},
  'steps': [{'base': 'D4', 'type': 'play'},
            {'base': 'DK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'C7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'eeb7148af9d66052741d9d5b17c11633240e7bb131c5386f81df917ff8c618e6',
  'requirements': {'C2': 1, 'C8': 1, 'CA': 1, 'DA': 1, 'S2': 1, 'S4': 1},
  'steps': [{'base': 'C8', 'type': 'summon'},
            {'base': 'S4', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'S2', 'type': 'set'},
            {'base': 'C2', 'type': 'set'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'eec2bbb63d7ab88302f096ddb368786de543175f1ffa6fb2ac2b57a5c8ffada3',
  'requirements': {'H7': 1, 'S3': 1},
  'steps': [{'base': 'H7', 'type': 'summon'}, {'arrival': 'front', 'base': 'S3', 'result': 'H9', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f0b64fd7044041dbbe3a914c324734b52891dbafa1b5baa68ff2c730fefa0012',
  'requirements': {'C4': 1, 'D5': 1, 'SA': 1},
  'steps': [{'base': 'C4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'H5', 'mode': 'shield', 'target_base': 'D8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f10c71148cbe9def37576234a15da4922e792ea990b51916ba3da79101d62247',
  'requirements': {'C10': 1, 'CA': 1, 'D2': 1, 'D5': 1, 'D8': 1, 'DQ': 1},
  'steps': [{'base': 'DQ', 'type': 'set'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'D8', 'target_own': True, 'type': 'play'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'C10', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f2b2d5a8d252fc6da3cb07f7d5977b8950c679fd9700edd05ff900f0688c39db',
  'requirements': {'D3': 1, 'H8': 1},
  'steps': [{'base': 'D3', 'type': 'play'},
            {'base': 'D4', 'target_base': 'H6', 'target_own': True, 'type': 'play'},
            {'base': 'H8', 'target_base': 'S7', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f5170b003b68611ff1260ec9f9a8e642a6c99c0e48880280046a4e5c07754502',
  'requirements': {'C2': 1, 'H5': 1, 'S7': 1},
  'steps': [{'base': 'S7', 'type': 'summon'},
            {'base': 'C2', 'cost_count': 2, 'type': 'play'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D7', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S7', 'target_own': True, 'type': 'play'},
            {'base': 'S7', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f5d903dd2aa85d9988a7ffe5250c53670149be080f1f55fd7b90b7ef03796655',
  'requirements': {'C8': 1, 'DA': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'H8', 'target_own': False, 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f736762fc7884c44d286ffd74cf093b7c681eea5beeac631affd6c4eb84a11fd',
  'requirements': {'DA': 1, 'S4': 1},
  'steps': [{'base': 'S4', 'target_base': 'D8', 'target_own': False, 'type': 'play'},
            {'base': 'D8', 'type': 'attack'},
            {'base': 'DA', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f79a4f329117413445a4c880f25f4ef14e5776e140c802e28132c20312bab746',
  'requirements': {'CQ': 1, 'D5': 1, 'HA': 1, 'S3': 1},
  'steps': [{'base': 'HA', 'type': 'set'},
            {'base': 'CQ', 'category': 'monster', 'target_base': 'HA', 'target_own': True, 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'HA', 'target_own': True, 'type': 'play'},
            {'base': 'H8', 'target_base': 'D7', 'target_own': False, 'type': 'attack'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'H7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f82c01e034f65b3ff581e82b0194c574ffc299837e68ad5d9eaafb51ad09fcf9',
  'requirements': {'CK': 1, 'D5': 1, 'H3': 1, 'S8': 1},
  'steps': [{'base': 'S8', 'type': 'summon'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'S8', 'target_own': False, 'type': 'attack'},
            {'base': 'H3', 'type': 'play'},
            {'base': 'CK', 'type': 'play'},
            {'base': 'D2', 'mode': 'deck', 'result': 'D8', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f86c30759722ae1ebebeb2c0701fd5aee9918fcd77c4d58486fdaf56dde6889d',
  'requirements': {'C2': 1, 'C4': 1, 'C8': 1, 'DJ': 1, 'H3': 1},
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'DJ', 'type': 'set'},
            {'base': 'C8', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'D5', 'mode': 'shield', 'target_base': 'C8', 'target_own': True, 'type': 'play'},
            {'base': 'C4', 'type': 'set'},
            {'base': 'S4', 'type': 'set'},
            {'base': 'C2', 'cost_count': 2, 'target_base': 'H3', 'target_own': True, 'type': 'play'},
            {'base': 'H3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fa05de7535cf2bf6da28acdb9cebe86eb97acf8793a1b6558625662ab8363b14',
  'requirements': {'C10': 1, 'C8': 1, 'SK': 1},
  'steps': [{'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fc3b3628bd3b6cd08d0366671b80a05a96e1ad3ec317858918b4c94cac77bafc',
  'requirements': {'D6': 1, 'DJ': 1, 'S7': 1, 'SK': 1},
  'steps': [{'base': 'DJ', 'type': 'set'},
            {'base': 'S7', 'type': 'summon'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'D6', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1}]
