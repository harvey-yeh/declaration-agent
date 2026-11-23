"""Rule-verified authored reference prefixes, not unscripted self-play."""
REFERENCES=[{'fingerprint': '006ef58ca4955c9b7e19e6ab85b18e7c9aebad1b8f7eff38a5726284b37f1c95',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '00bdb1864e7c30d0e9656180f19a6a3305a3d236e55cd83cb4749cf145086693',
  'requirements': {'DK': 1, 'H3': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '011b4932ef2d44707b9ed4b1834699074f5771a7aba7eef293901669665cdccf',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '01817914f6a0b76217c7617f58385b7356c6f253ffefbe5de01e9f0e663eeaa1',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '01a9931bfb0afd6a7d6e387f4ec6dfe74d08c02da02b807e9f4add24c85b0808',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '01ae3f61bf6cb344ccb081da9347d2d9820a009b6b6bd88894ae0954b3af342b',
  'requirements': {'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '032bf3a24fdbf93c647a603a9d8d376912724bcf325fc5561fcb1b02817f4b4f',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '036e12904d2ebe8b2c3b5c2f0621cf26e40f8f9c21c974c69d946cd46a0f8504',
  'requirements': {'CQ': 1, 'D3': 1, 'DQ': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'type': 'set'},
            {'base': 'D3', 'type': 'set'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'H10', 'target_own': False, 'type': 'play'},
            {'base': 'DQ', 'result': 'C10', 'type': 'play'},
            {'base': 'CQ', 'suit': 'D', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H8', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0399a59f5906f2e7adff7db18eca9ba7c2b28c00f345109a2384e5e4b9297162',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '03fba7d36099338e89491c5fadac0be76434707d0a88d9b07478e8b49874eec8',
  'requirements': {'CQ': 1, 'H2': 1, 'H9': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '05160b468b9480934dd822817f8dbf5453cd2fdb16973fcc8eb2ec2810431222',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '07889253e236eb5931f1c2e6e242cd3a118eb9ab37800e81ff2c0bd23144fad6',
  'requirements': {'C3': 1, 'H2': 1, 'S3': 1, 'S6': 1},
  'source': 'authored_reference',
  'steps': [{'arrival': 'hand', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '07c899d5b8f5e64ca80fadde447d0f43905af6bb43dc43db393baf2f639c0c84',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '095f11015386337f26d6cb9cd6e990c14e0d1ae6d5ecbb33134b0c880087e7bc',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '09ae2c044d7096b73e36d07f96e59d73752319577f8bd554624a795651497c1b',
  'requirements': {'H5': 1, 'S5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0a40f76feec5d1b3020e459c77c0972221aa9ea1b8b8b28d4f500f52d8fc4899',
  'requirements': {'DK': 1, 'HK': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0b1a9bda35b0e4799f06caf51423c4eb0f018327cd62fc0f59bf8bbaea47404e',
  'requirements': {'D6': 1, 'H2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'target_base': 'C10', 'target_own': False, 'type': 'play'},
            {'base': 'D6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0cbf04c0bd9d74fce4c2f1a61ae6b3c17d512aaf55f5e53e5b211db51e147dea',
  'requirements': {'C8': 1, 'DA': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0dd9a101d342b208a05cfad9311c3b3f8cd44e98f8ec657a8d13235aa3fb9ae6',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0dedf8e22c4e135384d68bcaf51e834681a1f90456cfe561570d40e6a135646d',
  'requirements': {'H2': 1, 'H9': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'target_base': 'H9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0e6f02cfb20d9ba9d76209be131e38d8a4a3cf2fff08832b2ffa64918707c156',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '0ecff54b72685451f9ac4f5b09a02e4f40d6faf011f156a4869c72aebb0dd8da',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '12e09057151f51b7940d1ee225f44540d6fc5274fde405dd237744f9b11bc5ae',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '13d4ffc8729d31e68030f30513b196222a53668c2a4f7877cb347e75ff2d17c2',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '15ca0f2846eefa913ca86cf182eccbb921dfc912acafde581149b5e669d37f53',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '15ea639b38244abe29509da804641214938d282c888de142f76acaa89287d01f',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '162a0b5387a859042f9f7d126c6050d76f80eeccd4afa62d5ee9c16ba5279b8c',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'S7': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '163380174cac23e0b926d7feeef4ef3afffb2fa1d33cd4a43fc0fcac8849fd23',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '16b113ee89f22d4895d22511f822cd5e78744bd43c6692b8e0028eb6e4718177',
  'requirements': {'C3': 1,
                   'H2': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1838cf884399a0b6c4a07c80db7cf797b17790a97034dcd875050e3316643c14',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '191d62b3dd05a48ef05ab8be1c0bcc091bb380138933a3300656e9ed40c2258b',
  'requirements': {'CA': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'H5', 'type': 'set'},
            {'base': 'CA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '196a5b3ada8f1e59284ae503c8cd8dd90bcaf55ac4b1ab36ce9725d573849d8c',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '197a75ede72ea96c7e768ced3ab2501ac40b6de5c8a3b374e59814927b24d2cd',
  'requirements': {'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'H7', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '19e96cf366fbec8da83952471f6a604ba9206fbedf08fd0b0b755a84c761825a',
  'requirements': {'HK': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1acf7e61c5f5f757335df20a1695727f111a7f49868a16cad9d1fbd0f3267119',
  'requirements': {'CA': 1, 'DJ': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'H5', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1bd115b870f77b2ec0e76e1c2145d160b49e3dbb752df042af868ec1e47aea4f',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1ceef4782330d38e9760b0b1f723cdda46a03c8d353e1fcb4dcd911ca0113515',
  'requirements': {'C3': 1, 'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1e201e2e29c6554ceef90390e9cd3a13640fc95ed345441ce2a5b7f5ab06b012',
  'requirements': {'C10': 1, 'C3': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1f7d58a51a0cbcccada3fdfe8bd005063acee66c5f2d1a373fbcb64af90ba898',
  'requirements': {'C10': 1, 'C3': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '1ff95a25eae97216976c3cebe1e20ff4d05be302dddfdcbe5d4a98de02e18aa7',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '20080c0db4671081722763d0918561769cce86f3fe55560a16051cdd4a277c11',
  'requirements': {'H4': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '203973f735101022ec85836b27877dba320c906db0342eac72c28838b9079fff',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '207801a39c7d395d9f8463e14de3117d457fc4354003cf19d35ac539a1f9c7fe',
  'requirements': {'CQ': 1, 'D3': 1, 'H2': 1, 'H9': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '20bd99eee50420053e69dd733737b239f2676b802b24ec8d06872dd3dbe7e44a',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '213aecc9521318282aacef06d696275df77d212e9409c59b314bd6887cc7f356',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '214218eb392fd1d8a240e95837266156b7d702f6428f698593ea87c75f9ee64a',
  'requirements': {'DK': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'}, {'base': 'DK', 'type': 'play'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '21c54abd5ca05ef4606923fea7eb081c8315fd9b266dc92ebc9f6df904b4542d',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '21ca77017e766a4623efee22757a97317d15ad1c0e130416e5c69e1bc6f277bf',
  'requirements': {'H4': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'}, {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '236f227ae656d058f084cd34f44fc4da1764df6c8c52e0754ba70465799ee076',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '24000e2118252dd4c97638073be9df2d95c1e7d940250737d1e422e425b9a006',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2443016d88fe78077956eb15be1d04435aec3cd4f20bc8f22ca3b7bfe8ff26e6',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '25a38aba44947e2e5a9c18c7586a19626211a49753cf962a363f1c2ae6b18c90',
  'requirements': {'H5': 1, 'H7': 1, 'S2': 1, 'S6': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'S6', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2675528c59b5209bfdcc6076b363866d0c63b10a935468c06dbe2d7446c52a79',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '270679a7171771f295a94b3989c7c1d7c7c620f2b1bf6cae114fb63b2bd6ea8d',
  'requirements': {'H5': 1, 'H7': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'target_base': 'C9', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2730d8b81482f7187da696695d5e23dc36fda04b705cc6b1c6f2a7f6e699db73',
  'requirements': {'H2': 1, 'H6': 1, 'H9': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'target_base': 'H9', 'target_own': True, 'type': 'play'},
            {'base': 'H6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '27568c4b45c82f3e2dbafee86a29c139447bf8576611851b457f147e03dcd9f2',
  'requirements': {'DK': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2827d6acae06ec7c256e15ac19256095ab551c9d0049b458cf1cf655ebcd6ef4',
  'requirements': {'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '28d054c53dc2720bc25cb695b07564033d6250c1e3d10ac20c825d576ffe0770',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2a1532baeba7c556e6046dc0bfd069b6c94dfc81bf1b05200850b53591a9cde6',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2a17a650cbe744a7e1e0df9507d66f0ecc9c5a5deb2f291ed26e2ed0b4d95356',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2a731b2ff0450f0349881f7b21dfd0b7a619b405173026dc8d59b95961716dc8',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2bb4a9feb388febdd54f47bc700667ff4440df290ce9e9264ea3a7f6e01c3281',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2ced51e90fa9aaf305b6f5197a39c157fd97a30127306b1491ad21a2f87d7b8b',
  'requirements': {'DK': 1, 'HK': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2eaca1aa4f77e0f074ce48c7efbd34e271d6d70aff024dfd32fbe6771bdd0926',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2f1f73171424d4f8e9edf014749c928d7155e3162930a315a983c607acdcdcb5',
  'requirements': {'C3': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2f52a08fafd130267f88b16e25c0b12d2120f12452fc4d898a251705f7e0d719',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2fab23d61286b4f3a62391318040905f8b82b0c65b1a7aa94e66bd566545c2d6',
  'requirements': {'H3': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2ffc60c3dd72995d6f7ecec348a84ade1f49e33c1c55d6582d12d8918c0dc246',
  'requirements': {'CA': 1, 'DJ': 1, 'H4': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'H5', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '2ffce21e206d93e3a9c8d4d01f313e821fa5728d4219a5a383c83be243ab782f',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '300c554fb6b5635559060b9e5415009f8da83df9667d3df5c9d5430877933121',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '313605dffb74b1a4d1c390f43e40901bda6288cc27576829894576b8f54b7c6f',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '31716ace7d3dcca4dd2cbaedddc7d6f8d3bdc2259351c2d1acfb78237554349d',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3183992c5eb3319c1b4dde818003ba10cd5b919e52a22fdefffa87d17a03296d',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '34724823fdda9101b955850cf798c2c943759d0f3232ffff216ff65f669f81f3',
  'requirements': {'CQ': 1, 'DK': 1, 'HK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3556a05f5171cab95b0c1432b8b1d494f9911134b1a9be4726e42e3f380e8a2a',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '364de0721928ec27b75f8aabfdd078d21852cf08195929d890218da8a23d8de3',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3718aa5a583a5d15a328293494855b629fbc80c9a16c9ec6c39a0e420c447ab6',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '372a0ccb7b6bf64fdbe58f655c0fdfd475509d81c56b93be1b72d0ac30e9d777',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '38c8d2a2de29961db4054afce1012f6b49421eb94dc07f6a0f4b22280f02e911',
  'requirements': {'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '38e07b8f0d6d8296d3b0bc71bc5b6894edfb8c7713c1ab2593187e0ad87ba211',
  'requirements': {'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'}, {'base': 'S5', 'type': 'play'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '393ec72e8285159a2636d4f02054bab82e6a3a05dc3034193e1155fe83f18535',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '395e2a2f3e5c327e4b8c9aec79ea4d501ced8e855256938e148ab7168d17571d',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3a487e7bd87f14c91cffc722f81e126012ca3570b7123a57daebb8b7803e4f36',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3ada9b3f69d9c82c9f073ca7765dccd51e5b78cb3d01b153f0f62a77b2d6cab7',
  'requirements': {'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3b450776dade42f5cf479a1aa6752ccf94fecaf05fd41854f1f33198cb634398',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3b62594e931713161bcc39d22aef4114838e9f693e41f31ba631cbd21a146828',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3d79a48adeb8b284c6b6363902e509f2836a21f9f23575910e2e0d07d5cb8829',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3db26e9abc5bddc6093f26d391a78156573975ebd0ea638049acb8c16427d154',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '3df733ee29a1eee3f87d2f986d395498ed6d5008cb8974db6d23bd46174d57c4',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3ed5a9b0edeb6f51107efbfb50deae6451f966ce10638cf2e56398ce30d35c12',
  'requirements': {'CQ': 1, 'D3': 1, 'DQ': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'type': 'set'},
            {'base': 'D3', 'type': 'set'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'H10', 'target_own': False, 'type': 'play'},
            {'base': 'DQ', 'result': 'C10', 'type': 'play'},
            {'base': 'CQ', 'suit': 'D', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '3f4786d13b661147b651a1d9f1e38303caf94d39a17da988a96565b9a97acb96',
  'requirements': {'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '40e7f05b29f0adc100ca4ac90a35682a09e20b8b814596f469e6dc8c7346402b',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4145e8264c65ff464178e4e884e8ce80a89f503a5507ac2766e195ebeb8991c9',
  'requirements': {'H2': 1, 'H6': 1, 'H7': 1, 'H9': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'target_base': 'H9', 'target_own': True, 'type': 'play'},
            {'base': 'H6', 'type': 'attack'},
            {'base': 'H7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '41d601d4a041259a431466e5b780a5d0bb7eca54ff897e3694d011e14c567c15',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '41eab28c34fa154a9333fbc12e15f39be25d4c625b3f11f2e02c5a840ca0f34f',
  'requirements': {'DK': 1, 'HK': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '42d066893efbb964013b96006f68c110f131d68150c09fea39cbc9ba5898310c',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '43360f38080096e0f777df60ecf5ff26e955196db8f53b3114cc33fb53cd218f',
  'requirements': {'H3': 1, 'H4': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4580ae606c7dbde5657de604ce575a0858f2e4a8efe425a4f971d30c39dc672b',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S8': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '462899c6e48d7768bdbeb784a2ce83d344a1adb69fbbb8d1023fdc8a36ac06a6',
  'requirements': {'H2': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'}, {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '46c6a4ce1358426a9969a7a09dbccb148801e7d7bc62d5640cc202b9233720ce',
  'requirements': {'H2': 1, 'HK': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S8', 'type': 'attack'}, {'base': 'HK', 'type': 'play'}, {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4730acfb3c342d3e95956eca94590f2143be2e27bf1acf91b0dad2e02536c7bb',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4877ec19b7204fcce4fcf4895ba1974aacaea4f5618425ec8427d46e31483f7a',
  'requirements': {'HK': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'}, {'base': 'HK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '48e9a8bbfb37dbed1f17f5ccdb5e60870d0b16baa2c5580fa5652bce3cda2427',
  'requirements': {'DK': 1, 'HK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'}, {'base': 'DK', 'type': 'play'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '4a82c43c82708aa98052fc7e1db6b9f0b1a8df14af9ae5af4fabc0efcbb8e3a7',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4b2193df2e7409cc867a9c0cb42697526e45ed885a4470a81b94483aad58ca3c',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4b515bbe2b12c4b13a7fde7e663141e7f5258580a907779fc1beafda04f93cb5',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4b747a7d7c76f77ba89e837a210a4da251b5cec11d6f9380e64eb1e38f3c7148',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4b818301e853d4589efabbcc1282e82c02a01953ac197ad6ab63ca33b922db96',
  'requirements': {'C3': 1, 'CQ': 1, 'D3': 1, 'H2': 1, 'H9': 1, 'S2': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'C3', 'target_own': True, 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'H9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4bdc1962b2ffdf6802b768a59e543a72a455c75d4ac5c958a908ef2f03645a20',
  'requirements': {'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'}, {'base': 'S5', 'type': 'play'}, {'base': 'S5', 'type': 'play'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '4d720d714f3ce5d906cafe020e2577d603098672e32ca8e2d078305054d12f1a',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4d7eb4f64eefe89f27c1e368f0e3514bc476622b2e8de126463dbf6e97a86904',
  'requirements': {'DA': 1, 'DK': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4e7667b2426102c30a1083e6bc62af25b13c2c81289f1b8942527dfa61f5e34d',
  'requirements': {'H5': 1, 'HK': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '4ee5f7e5e4fb40acd0a58d64f0a3d6a191e094965d3d7491d69741f827d3a50e',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '4f479e86cc9d35865cb8ae13e0dbb297d7887e5143835ae354228a3f674eb6d3',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '50f69ed523114db5770bffac6f666e3401094d6719b6867064a7aec91e1d2dc5',
  'requirements': {'C3': 1, 'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '52ebc97a61af95237d168c246a33c2b3f3e149fa198bf8e03131fb3836f7613c',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '54e52e22f1ee700132eea6a499238c5307ae4475c4886449bf36cba87b3c7b15',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5561e06cfed63d7ea9cc5cbf669274c78059cc65b9c032778b3e381f84b77398',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1,
                   'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '55e53a665468e1526fbd68fa7f3fa5604cb5329ac3d06f969642fb772f399ef7',
  'requirements': {'C10': 1, 'CQ': 1, 'DK': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '56bd1fff75dda6df9aecc391805947a3ec82972592eb1060ae26eb961cc6f408',
  'requirements': {'C10': 1, 'DJ': 1, 'H3': 1, 'H8': 1, 'HA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'HA', 'cost_count': 1, 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'H8', 'type': 'summon'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '57144a4e0ebf95182e603b607efcf0c6f35a0418593393dadd1328a777f1f773',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '572def3488996f7501693e6994b756ca61aef8a37504f46f6b8abdd77be24af3',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '575a23e070023e372c3826a6b55a407747f37db8f279adb0c686417f8172fef0',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '577fe9b028c62955d0aee8773dd34ed300f44436c80d483a590c0d414b6db177',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '57eab0655617a870576b25942be7798dd3115d174b9b2dad84fd4859d0f35d07',
  'requirements': {'C10': 1, 'DJ': 1, 'H3': 1, 'H8': 1, 'HA': 1, 'HK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'HA', 'cost_count': 1, 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'H8', 'type': 'summon'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '58da8c25585f2ec94583f84ca9f34511971821c494535ad3f12c9de622d9a0d1',
  'requirements': {'C3': 1, 'H2': 1, 'S3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '59c6a62d02b599ed953922c7d8cea997ab12ab7763ab91038aad19260d5ada64',
  'requirements': {'C8': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5a39c22f15a35f77a0855dbf17ce2f5e98255a36623e3bc56d4dc75981822f4f',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5ab3be71e580dbd65c63ad52a641bb17f9ac30055f5fd7a430f1a3796607cd31',
  'requirements': {'D5': 1, 'H5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5aeebaa90b10987acc880505cd5b67aea7be0f2a0b2a3eb2d19b9a77aba122e8',
  'requirements': {'C5': 1, 'D5': 1, 'H5': 1, 'S5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5bd3f0db49db2b06ea4d56e3708b02e585ecf6290d004e7ce1d2d2ba90ee4886',
  'requirements': {'CQ': 1, 'D3': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'type': 'set'},
            {'base': 'D3', 'type': 'set'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'H10', 'target_own': False, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5c91e6c098b202fa036c725ece92c98eb068d7ac363a1caf806de7bc2efbd4b5',
  'requirements': {'C3': 1,
                   'H2': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5cc01a06070a3ee9dfde382f1f79a1a296e988d2d15a5b9e6cc3deab5d25acab',
  'requirements': {'HK': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S8', 'type': 'attack'}, {'base': 'HK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5d627ce3fa9f46e8301f59f851fee4eb68c06068236db7b503f99a7e11cc1350',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5d9723ef0a6fbbd8fc58110f0d87f2640cbbab88e169286ed2cadbd2380f0576',
  'requirements': {'S4': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S4', 'target_base': 'C8', 'target_own': False, 'type': 'play'}, {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5e0474d396ead49d2e1be4de80a72505edc25e980d3f3e636952b64ac919f561',
  'requirements': {'C3': 1, 'CQ': 1, 'D3': 1, 'H2': 1, 'H6': 1, 'H8': 1, 'H9': 1, 'S2': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'C3', 'target_own': True, 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'H9', 'target_own': True, 'type': 'play'},
            {'base': 'H6', 'type': 'attack'},
            {'base': 'H8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5e4254567bf83380d6201993837d69ec589366f72e003c9d48647fa1308b5658',
  'requirements': {'CA': 1, 'DJ': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'H5', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5fb0f4a4b22bfdffc27c9e3ef29f278fc218628469279edb572d5dbd4ea6dd19',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S8': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '5fbf46196847d89472a538217fce9638548436837242e6120b102a61ebec032d',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '60431816d04adc20648bff730a43349b81fd6a2b0dec2ea1d248bc9ed5bfe193',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1,
                   'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6174da642b0414830ce605c2a8b2331c1cbdb633587983304c65216d18b6d120',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '61b0b91652e7561c04bfea200c8bcc1c78ac35bc6bf684ea4c584f7ede574685',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '62720bc53d9315b07940fbd71c591c2a3aa4b75eb7f684fc41429913a3874ff7',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '62bad1eac50f3738732323d95673095c292ba0691587434061b0665cad56f02c',
  'requirements': {'C10': 1, 'C3': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6333cca12175de6ff9951cbb2dcdd1a09c3492f6ac1d24a51de2d981f4528671',
  'requirements': {'H5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '63508ad3d15e84bf0bf0c3637fd7faa647b6d17ae4ab075206509ea1bd89a154',
  'requirements': {'D6': 1, 'H5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '65a12c574339c8ae7ff524673f0893d8df600ccb495f4eb5764974920f7b2719',
  'requirements': {'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '661fdebd935c64e4ed4c6965e42810bb69607510bba41a2dab5870f858eafe02',
  'requirements': {'C10': 1, 'CA': 1, 'DJ': 1, 'H4': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'H5', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6625e78f9792846b5bb615adab0c4827c9249398c170071f81421f10adbdb7ff',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '664edaa51808315d6c401879749ce4571101c988433457642ccd7669acd585de',
  'requirements': {'D2': 1, 'D6': 1, 'DA': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'type': 'set'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '670ea3d7815d930a99c57fbd6870f39c5e2e3e77a406c7e42a41cb7aff6c7054',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6752584d097758bbfefdd03a121cccfc982ef7cff929a08ca181da1a1ad9aec7',
  'requirements': {'C8': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6760334c6219115e16dfdd12d312245849e90ff57d1b183b1135ae86bafc840b',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '67e736a3aad31ebdeb6bfcbc691b152c65a5ccbd103d5a2523428a16ccb34a5f',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '68a2204ecebbd06175e6ef9158e22b350c61e5ba455d38f99f186abb74f4d30d',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '69b832226197277de07737fe873620c44995d542639b0eace435fcaebf136cf6',
  'requirements': {'C10': 1, 'C3': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '69f09e68523c4676bcd12f84b8799eea92f8ef905d36f98a04c71d65000742a4',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1,
                   'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6a6e0f1b52a12f98a254d3e74cd0b690383870ef9e88514a7fa6306119e4ec80',
  'requirements': {'DJ': 1, 'H3': 1, 'H8': 1, 'HA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'HA', 'cost_count': 1, 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'H8', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6aa36d16c0a507b63bbe5bbdfc162f88ce57f1c5754d978bdfffa0a0d5f42fc8',
  'requirements': {'C8': 1,
                   'DA': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'SA': 1,
                   'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6c46079c51475d1c8900621804e58e813597ec46eea1548d98f348aeeb0e2565',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6e6a0757c1d7db814996457a3e8f2fb750a4d47725dac53fddf0032d5f5ec8cb',
  'requirements': {'C3': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'S7': 1},
  'source': 'authored_reference',
  'steps': [{'arrival': 'hand', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6ea16eb041abe74e76b37d2a87c01b0bc9f634af75ae174f9e3aa852669fc4e7',
  'requirements': {'DA': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '6ec65d2e49c92a288353fd52f09138ab672edcedf49a9e0c03416a60c505f2b2',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7079c28b7fac626a2f8df4ab53cd1f3dce3c11a78c3bc132b3b4f58395613c9f',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '71a3376725d0b18f9c73fd9800bca13f72ff330dd919d0fb6522a41cfefe967d',
  'requirements': {'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '71f3a8d7cfd7ca9012ffcce710e28157dbeb1ba613f2da7d9e9c5d132cbf2dea',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'S3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '730aa41dcc83d537c9bdf9df968461773298949a15c1abae67c61eea629e6dda',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '74367c4d620c8568a758e676b44a10ea819b40fe2fc765a7ed9eda901e495582',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '747d3a39e3f0a9eab160f4293ab22770510aded9cbd9a06cb49a18402cd5ae55',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '752299de28add3d378eeb38cc0afe34933811cf56dfe999968a2c9e0c60c9483',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '75a60b03c3db46dff69f46d893d1740d212c1cb061c67532816da6a4323b9925',
  'requirements': {'H2': 1, 'S3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'}, {'base': 'SA', 'type': 'set'}, {'base': 'S3', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '76a91d2da7bb1d0e1615f6d29b5df192ce21de5b06fa7fbd3b4ba5afe2afa8d4',
  'requirements': {'H2': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7726ec35cbd076822b4969411e6b10cfdebc847ba81e0326e6f3b9f8eb1e822e',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '77d51865131d74412339bb1077a0015fb076a80f288391b98467df3271a84de4',
  'requirements': {'H2': 1, 'HK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'}, {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '78555f9cd8395983fbcbea6046160dbd9f01fc45fa0dae547801826759aad372',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7884af4f238b0d16e85d99221a2939ad2a7c67e7852e160c9e3b735e61ff2341',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '78d2dbc43227e32423ce2be1abb35efc8aca592c965eed735702a4bd25160f26',
  'requirements': {'C3': 1,
                   'H2': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '792e64e42bf217444db2c9ea279da515f01a7a6fbd18142a5d718d908476735a',
  'requirements': {'DK': 1, 'H3': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7936d170071f3dbc5db3dcfb29a45ae5a0cb3b083052c092857b8a3d1b9ca90d',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '795877da3578ece921378cb822d69cc983bb67d0b8a0c485bbb073f601e7b550',
  'requirements': {'DK': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7b391fb94422f43f097be6cf5e634258bbb7576dda937a41cd7a773646828900',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7e3f93f9273b9b041b447475cb37c3019307a6801710ea70509c014d9240f038',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7ee6df8a809d6b93806c492439d47c343f2f592011e9c1d7b6b401d59c367a61',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7ee99499bdb7a705b35340a8fdc561b9b63177a3333b9a3d6dd2520ae34d5524',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '7f4ea5d696fcfe577a96ac8cc1dcb424464123c1b1c3f7f303923a97cb2ecec3',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8017de507276127a35e9bea3f3c47faa4e4fa9eb2fb9947c33a750ca2eae029f',
  'requirements': {'DK': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '801a88dd12da23e130a4edbc7e949b02ef84bd0d06397106edcb2cd82dcaaa01',
  'requirements': {'C3': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8023921e22904daa189030c6217e9f3f7961d09063dc4118adc5437f621658e3',
  'requirements': {'C10': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '802a5262f5641c137f6fb5e6e29c4b8ae4a4477038e72ad7ef7a816dacd11fc8',
  'requirements': {'H5': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '820f9428cd3d317b22eef09f4363a58eedacc01785e092de67852bb28b2bc47b',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '82dfe511c8494e18ec0b394253c5ac53c8c8253d58a2bfedb620c129c91eb471',
  'requirements': {'H2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'arrival': 'hand', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '84c7a93b95a16ea6ec72603ff214920498c511f72cc8abb974b8e003a23f2d36',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '856344b24458993c52f009df1df4ddb9278cfc65597b1a668c947bd68001b605',
  'requirements': {'DK': 1, 'H3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'}, {'base': 'DK', 'type': 'play'}, {'base': 'H3', 'type': 'play'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': '85fa8782f78d9b9e8be72be14f23036591c7046dced269820ad694f8ece09c0f',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '860dfa30b8861c856d8f809cdf796d39f94c640d48d4d3c8915f0645b85182b5',
  'requirements': {'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '86ff96a7aba274fb112816998a0b3c09eb4f14b14fcd11ca5d10f3dad1e3e85b',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '87a365e377219c8293ca5fbf903506e0b37778ca550da7c5e15dee020f1bb172',
  'requirements': {'H3': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8818aa202dbf985df2bf2c7b300a36d0037542834dcc1e6db1940ef4c753f195',
  'requirements': {'H2': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'}, {'base': 'SA', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '88d377059a424463aa0a4891a35303f02b3521c1c5061d93cea6c4383f8e5d44',
  'requirements': {'C10': 1, 'CQ': 1, 'DK': 1, 'HK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8a12217b8dc1aa3acea02a475b983d675fe7518c551996372d420d8ea1735891',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '8b19aad00bf9e1aaf59fcd635fda5a5aecf670b76f02bd91272312a67bb6fea2',
  'requirements': {'C3': 1, 'CQ': 1, 'D3': 1, 'H2': 1, 'H6': 1, 'H9': 1, 'S2': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'C3', 'target_own': True, 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'H9', 'target_own': True, 'type': 'play'},
            {'base': 'H6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8c2dc86e9b0cf16fcd954a8f7873ebea32df81ad109d208c697f03f461998c78',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8c5ab58979efe9ae7e4c9cfbae7a57182645f7ec9afd51e330f776801b68cd96',
  'requirements': {'C8': 1,
                   'DA': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'SA': 1,
                   'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8cbe90f77600c437d1fd95966970404e3d2ce19577b5f485c10af8ad875744f1',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8cf316da22839216ee15ade7132d738320e80c2808d409d2d2b2b8fc7ad8007b',
  'requirements': {'C3': 1, 'H2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'arrival': 'hand', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8d77660bdc148700f91e3b217b17918d00fec4c6f69ac168c8c67de2801d1c14',
  'requirements': {'C5': 1, 'D5': 1, 'H5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'target_base': 'S8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8db587b9e1a38522542d011d55f9f94264a601d8197ac77112ab73d8a0c1f091',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8e942bbe9545e5e925e647b9a1b9b9ae85a56a919129f4488117d6c4f6aebb77',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8ead116199c97a41c63af5b8b49709001b296b93d97ac94026db7e5e685eb8e1',
  'requirements': {'DK': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '8f570f71cbc85720b73f9a17abb2c8660a0a9670a5e28eb6ee97c4b62ef83a31',
  'requirements': {'CQ': 1, 'H2': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '91286635d0403f1fd9831d7a9326d07f56b6fa34f95128385a965a85ab65cc01',
  'requirements': {'CQ': 1, 'D3': 1, 'D6': 1, 'DQ': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'type': 'set'},
            {'base': 'D3', 'type': 'set'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'H10', 'target_own': False, 'type': 'play'},
            {'base': 'DQ', 'result': 'C10', 'type': 'play'},
            {'base': 'CQ', 'suit': 'D', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H8', 'target_own': False, 'type': 'attack'},
            {'base': 'D6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '938816f07a9380f57f676b2d949ed16f14d92411ca94a6b2d5781582036f2077',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '96003fb77123fbc67da2709df4696af2d5866f3dc52bd6fbfb720622937d0f5b',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '964630b4d35f6d69eba54ec0ff27a3e1a24c22ab93941aac4fff59f41847842e',
  'requirements': {'C10': 1, 'C3': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '96bc09acdc866e2230ccc5cc6436f5ca2f469236b410536d92040ef480173d02',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '99c5ef89ce18373870c260697513b0fc4c607493dc9a3d1fca26f2dfcb1d04d3',
  'requirements': {'C3': 1,
                   'H2': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '99f470daec9bebdc72e94d9cab08e285a1c069901044ed267e2c1c2e748647d4',
  'requirements': {'C10': 1, 'CQ': 1, 'DK': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9c99183163520515bb0833d7675a56217e5acabfd8e0723b10d08e84a18ea622',
  'requirements': {'D2': 1, 'D6': 1, 'DA': 1, 'H5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'type': 'set'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9d205350cafc4f00eda7450be185df611ec3f46e75ad87cc1a06ab35969cfd68',
  'requirements': {'D2': 1, 'D6': 1, 'D8': 1, 'DA': 1, 'H5': 1, 'S2': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'type': 'set'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'},
            {'base': 'D8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9d557af04fcc3599f0633aede0e928ab5e971c8007529cf5d2e9ea4eab6b8631',
  'requirements': {'D2': 1, 'D6': 1, 'D8': 1, 'DA': 1, 'H5': 1, 'S2': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'type': 'set'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'D8', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9d610ad939007f9b8872a1651dc09cf5af317a07fc1c0ddfcc1348badc8bdc85',
  'requirements': {'C5': 1, 'D5': 1, 'H5': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': '9db44bb0d4fe5951172c6006f96f9223bd441d9e37a0f86a15ae4f8f567e8ff2',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': '9e6e1fd35c428b43b2370984642349d7c4f9fdf2df143a36d8fefd81edd732e3',
  'requirements': {'C3': 1, 'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a2d119754eedbc0cfd7fa3ef95d332b14999c2744c78138287850a979b0f6242',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': 'a3e873580ee7865b35ccd93956b9b8cfd8f616f29b2389a3cc11d3da740b0b45',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'SJ', 'target_own': False, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a4822c56b1790b55ae945c1e3c2ad77830140364450712a483787ec1586804f8',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a499c83e687da1e15fc17a9e97b46392329469e2a180a5046faf57db7f37f50c',
  'requirements': {'C8': 1, 'DA': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a540fd11e2a6747adfe2528463ea73cf519d897745519cf9e372da6257a585c4',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a5563835688d4fbef0a7735e941195ac1cd9bf80a5073b35390f9b6c9518eefa',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a6956f989ab5e2c9659c36295c6ff3886741ebd5e0b2acef06e99dc50e99f9ca',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a6a239cfe3e97bb1dee795ebb31ef3e7b809eb01fa4bac45b21495b61bd382a2',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a7d8d60c5343daf3ebc398f0b40ef106c3208643c47b44c5e1c8898216c22b59',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a81a9ca591eb15c5f3eb308a6bc32952aa94578b7a1adb0daa0f1588763f0f58',
  'requirements': {'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a8e2dfb86a9cff4c57f42673e778aa0a5d1f56cb9ce8a14117b47d3d1581f057',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'a9fd27759b66cb874bae031242f50f8a7ee875967eeec993f4ebd6e37973a896',
  'requirements': {'H3': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ab8d28dc070005ab4c967b87840229cab2a701fc0b5406cfa9eab599661835f0',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ad5aad91d6f8ef0d2576d1c86759a7f1b992bcf0d155c4fe74fa479b3e0d9687',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'af677934f6717ac55379d53f196a0c856981a302e01720d891bdbca6b616f848',
  'requirements': {'D2': 1, 'D6': 1, 'H5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'type': 'set'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b051b24982f61e1e5c75003bf17cfd9d8c5bf544b3b4f6dae83ac5d3e39801a6',
  'requirements': {'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': 'b06a0074b3e05082147ec936c0d68a3663e53d4feb7cb58ba059f9d75bfa4e70',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b14cfbd2f2a1c1b8149c39c4c91dd756b1806dd80dee0f0f664479193aecbee6',
  'requirements': {'H3': 1, 'HA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'}, {'base': 'HA', 'cost_count': 1, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b16f7527328dc82882aa1e6160f548816be46ef89e5e51e8a7cf80c57bb1ae55',
  'requirements': {'CA': 1, 'DJ': 1, 'H4': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'H5', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b3a4d777834b990d064cc2b58f5dbd21360396317bd5cd185f169840f4ceafeb',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b3e5041ca0786b5d98434b65abb66ef9cbd13b4d960e536696a59c1579bf79b0',
  'requirements': {'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b4577f9aaffd5a5f453fb1225a102da1ccaa03acd1964ba24b7879353462cbec',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b5c509dca4a0a832cd6b12ea8b4b1eba0ceef7e5326574684fe40374712079bf',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b60aec655102897cb1d8b325412dc27abc81b81dbd9f3484c11dc0dde84b6a42',
  'requirements': {'C10': 1, 'C3': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b76ee67740f7f5b81bbae2e1df40778692af10c467d6717ab67c3907212b14ec',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b79f6ef05fae3bffd0b640509d1f2f1301e8db87278fa059ff02ca8a68a65c2f',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'b90c85877276f61273b21e086be39c8eb02a127380bebb51825b32bca0feac65',
  'requirements': {'H5': 1, 'S5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ba760edb7f51f0873da179436d6a1bdd79b70b4ad76b4a88b277182616a61d7f',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'bc26dc1ee907f3160d0b3e097aa7d32925bc8033792b8a8fe83f3126f81c9e4c',
  'requirements': {'C10': 1, 'C3': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'bc564c470fe0c1046d7a44c9ce2f7c957a6f5f1ebcaa4a34dd2760ef676ba1a7',
  'requirements': {'C5': 1, 'D5': 1, 'H5': 1, 'S5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'bd48fc90a90bb02792fc4d8dee8e66a1b37f0cbeed7f2174e19076a0e49b3c7b',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'S7': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'bf3d638e1d950d06e23404ac24e40e5211cbbe93f53155c65805b48ac550cc1f',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'bf55b7bc7854cde9be96ef4774a1833364eaa8362f5653737ee0785bbafa81b7',
  'requirements': {'C8': 1,
                   'DA': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'SA': 1,
                   'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c0960c64c9ca699db60ab82cc00afd57b7e53bfc3da925fe5fbc39b466baec2a',
  'requirements': {'D2': 1, 'D6': 1, 'DA': 1, 'H5': 1, 'S2': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'type': 'set'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c096a7a8f58968c1b2fdeb0e5c9719e70525a18713df713ba71128cddc296e18',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c1c13c71a5018b7cb8c8cc8282e647ddec3b8495030f51b92dfde063f601b7c6',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c21c0742c4dd1ae85d95e013990ccd02d149e095805b10e0983aa13c29656405',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c2fb322b310407dc3a5e70472622dcc587a6bc1f0eda9ab9457d8b942c92b98c',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c31a609a368c66fb9696a8dfa5f27aca8e81cd4ef6b7a5fa8b91df84d6935054',
  'requirements': {'C3': 1, 'CQ': 1, 'DA': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H2', 'type': 'play'},
            {'base': 'SA', 'type': 'set'},
            {'base': 'S3', 'type': 'set'},
            {'base': 'C3', 'type': 'set'},
            {'base': 'DA', 'type': 'set'},
            {'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'C6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c5ad7ece9bed56e78c6790fb795bccf13e8b1cfeeccd82c0bdfe4c6de58ec251',
  'requirements': {'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c65cab3d45c45b1049cc01003e70800d753d4853b1d8cd694470bd17279867f2',
  'requirements': {'CQ': 1, 'D3': 1, 'DQ': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'type': 'set'},
            {'base': 'D3', 'type': 'set'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'H10', 'target_own': False, 'type': 'play'},
            {'base': 'DQ', 'result': 'C10', 'type': 'play'},
            {'base': 'CQ', 'suit': 'D', 'target_base': 'C10', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'c9a2674c7fcc20dec87751f38fbc2ee2507d948afa0d2995e5413a761fdf241c',
  'requirements': {'DK': 1, 'H3': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cb28cbd6b54ab78d794b9850cf053f9cd17477cfdbba976a02b520e40074166a',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cbfc002c95183d9f5136fcd19987fa0a53c7c579ff0316ca820cba185a100e41',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cbffe5b7e08da8f8197c0eb3642b7826b13c9d09d06c897dfddc94763c02f11d',
  'requirements': {'C10': 1, 'DJ': 1, 'H3': 1, 'H8': 1, 'HA': 1, 'HK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'HA', 'cost_count': 1, 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'H8', 'type': 'summon'},
            {'base': 'C10', 'type': 'summon'},
            {'base': 'C10', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cc35f205efd3a5cf9124a90d422a23635412eedbd79d35c75f8dcb8de8b85713',
  'requirements': {'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': 'cd5d9722b03d308e35e7a835fb06460368b351c796cdc7c01afabe38745e8d35',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1,
                   'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'SK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ceba0b815efb01b712973cc442aba5a68cb9213fbaae094e6afa1b92aa6f42a1',
  'requirements': {'DJ': 1, 'H3': 1, 'HA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'HA', 'cost_count': 1, 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cf29cbd22aefcfca7090b104cc60b1f5e4a38832016d4865203f694fe21972b1',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'cf5e4623c4afdbe9633cd2b1288540fa49ea4039f143293a80b8ad88dc947775',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd24f8ae00af0fc9ece25f49c59ab1b3ceab02688aaa7386f98ed398b80f9bf9e',
  'requirements': {'DK': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd3c71727cf482a7e869449ea1828552cbb22520361e418995ed2c7b3819787a4',
  'requirements': {'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd424a25337000cbe43da19ebc402dfe36b1c7bf6db9e0ca3d818cce12459952b',
  'requirements': {'C8': 1, 'DA': 1, 'H2': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'H2', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd63096b2fdbb075849e288b5c7207aed9058dfcc6741d4e7c8441f1fa5d65f83',
  'requirements': {'H5': 1, 'H7': 1, 'H8': 1, 'S2': 1, 'S6': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'S6', 'type': 'summon'},
            {'base': 'H8', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd64a77e153a1d4a219a2850cedf33beb40ae601f83a86ca8355fec300e22035e',
  'requirements': {'DK': 1, 'H2': 1, 'H3': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd6d2746266e16fc5cd9adf9138ba3d5fcb09a355b8721b470bafc6102c2491a8',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd7153da4fe0ac1a083857dce6f4fd8364a1a541b0c9271be86e6f9441859d33f',
  'requirements': {'CQ': 1, 'H2': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd71a2e44c63326e9ed6425c0703f41293de8a13e5c0d3e36a0e512b2355f2df2',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd77f32f9a8f2865dc60b2a3a50828913bcfa3a8bbe855d0ba5ea4fb37f57aa89',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'd8455f9d9cc09ab8837ff16b5dffac0718486d16a0565080dd4798ace698bdf8',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': 'd88a5b310b3b07af1bcada0b32871f3533ae4727d66180481807ff387e2e4be3',
  'requirements': {'CQ': 1, 'D3': 1, 'DQ': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'type': 'set'},
            {'base': 'D3', 'type': 'set'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'H10', 'target_own': False, 'type': 'play'},
            {'base': 'DQ', 'result': 'C10', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'dc4e04095c312c0ade3a35a4fcfb2e99a40229df551fa82b5bd6efd4bd91f104',
  'requirements': {'CQ': 1, 'H2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'dc772cc5205e19687bf353d4988d5ffee4ded13b45be2949d9b65cdcbd805a36',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'dd16fbd1a3465e880a2f489617b468637e714d9344a423fee07eeab416f52dd7',
  'requirements': {'C3': 1,
                   'H2': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'dd5b22c94a791e6145667b0d069b648686d6b69ab480c00e15ed2e626bcaaebc',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ddcba5f06d43dc6501417a342fd2398bd2f26d02821380f0240a5d35a4a62b7b',
  'requirements': {'C10': 1, 'CA': 1, 'D8': 1, 'DJ': 1, 'H4': 1, 'H5': 1, 'S2': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'type': 'set'},
            {'base': 'CA', 'type': 'set'},
            {'base': 'H5', 'type': 'set'},
            {'base': 'CA', 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'target_base': 'D10', 'target_own': False, 'type': 'attack'},
            {'base': 'D8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'de225f4dc1b6c364f2d33e614d6f477b83a8ea0fee989ee36671b269f50e84b3',
  'requirements': {'C10': 1, 'DJ': 1, 'H3': 1, 'H8': 1, 'HA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'HA', 'cost_count': 1, 'type': 'play'},
            {'base': 'DJ', 'cost_count': 2, 'type': 'play'},
            {'base': 'H8', 'type': 'summon'},
            {'base': 'C10', 'type': 'summon'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'de8d1716f0491187769154203c73cb586e91ccc0c0b88da3edfc6d4643a1d2fd',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'dee2251c074f85d2229a23e2aa2bc254c1ddab638df5fe15aa5f5f943aaebcef',
  'requirements': {'D2': 1, 'D6': 1, 'D8': 1, 'DA': 1, 'H5': 1, 'S2': 1, 'SK': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D2', 'type': 'set'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'SK', 'target_own': True, 'type': 'play'},
            {'base': 'SK', 'type': 'play'},
            {'base': 'D8', 'type': 'summon'},
            {'base': 'D6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e0e00c611aabc3f7c6a41c0c1c2afada377ba7c5e4d77e21cfc846ad9c4a23de',
  'requirements': {'C10': 1, 'CQ': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'CQ', 'suit': 'S', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'C10', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'C10', 'target_base': 'H6', 'target_own': False, 'type': 'attack'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e18dba4d14952b683279af9a38bf2ca75ea5b958c6a8cfca9bf041682fbd2079',
  'requirements': {'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e1eb0a1cdec1a5596576312e7b743f8010777d69802481beec8f147228d0502e',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'H4': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e2eace57c4f990f0576407c6d0e73ada8fa779283c0e41c43f754c32a6f3bf18',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e421cc5e81e1fab71085c09677ba68eaaa048f6237e43692b17d02dd584e8d6c',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e4c995c34ff585ddcdc20053a440f116cb7e85725e567c05c9a0e3fb39dbbe4d',
  'requirements': {'D6': 1, 'H5': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'D6', 'type': 'summon'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'D6', 'target_own': True, 'type': 'play'},
            {'base': 'D6', 'target_base': 'C10', 'target_own': False, 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e599c9cf1caa3087656c0486e5b03a46af91b9cc8779c8a0268cf154af09cdb6',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e5cf82e05756bb6ad7f3d51beb64d99f94e22f0389bb8d6680be2ef89f436467',
  'requirements': {'C3': 1, 'H2': 1, 'S3': 1, 'S6': 1, 'S7': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'arrival': 'hand', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'e683e80d212b11fed78252de1cb8551e930b00d957ce982aafa9022383fa9ecd',
  'requirements': {'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'}],
  'uses': 3,
  'wins': 3},
 {'fingerprint': 'e965da3428d672b09148dc84e1ef63c882563f9f7e3e8150ced791e6c22f7d5b',
  'requirements': {'H5': 1, 'H7': 1, 'H8': 1, 'S2': 1, 'S6': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S2', 'cost_count': 2, 'target_base': 'H5', 'target_own': True, 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'H7', 'target_own': True, 'type': 'play'},
            {'base': 'H7', 'target_base': 'C9', 'target_own': False, 'type': 'attack'},
            {'base': 'S6', 'type': 'summon'},
            {'base': 'H8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ea3218a448fe7b54fb5e0cbe4477bbd8a492f4c74493a677bd3ea995bf05a151',
  'requirements': {'DK': 1, 'H2': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'eb4f58e622319cfe618825d0d126cd4f2c5cadcbe83e05d2807fd4a9463e050f',
  'requirements': {'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'edc68cc585644c325687dcafb3cc7806b005a900401793c1b2986c6438cbabba',
  'requirements': {'C3': 1, 'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'edf0e2635c5bdf75f9fbbf946f1c3ada8dc4949d2074a61c6df317d8935957a3',
  'requirements': {'DK': 1, 'H3': 1, 'S3': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': 'ee8d1fd4a6ec80399dbc94ce506a32c6b8d55ff7e9d2a0e545bbffd28f32a71e',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': 'efa18d25778452aaac577aa2bd580e27153903e44d9ed14fc69fa7543ba07d05',
  'requirements': {'C8': 1, 'H3': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H3', 'type': 'play'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'S9', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f0e6743a5f7bc0314fe86800f2d842970fb259237a78ce70f851ccf21bf9887d',
  'requirements': {'C3': 1, 'DA': 1, 'H2': 1, 'H4': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f16e5b7ce183e00b1c546437810e0979ac2ca40d567cbe285b0f23c615a13aa2',
  'requirements': {'S3': 1},
  'source': 'authored_reference',
  'steps': [{'arrival': 'hand', 'base': 'S3', 'result': 'S10', 'type': 'play'}, {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f25fd5a953724134672df6a20e1e2f52e6aa2125b7af170ce67f172cbb4f5b31',
  'requirements': {'C3': 1,
                   'H2': 1,
                   'H4': 1,
                   'H5': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f4bee5928c143249c15ad86ae66ca878929784648a44a3fb9fe60ba0b7a8f649',
  'requirements': {'C3': 1,
                   'DK': 1,
                   'H2': 1,
                   'H3': 1,
                   'HK': 1,
                   'S2': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H2', 'target_own': True, 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f7ce4d927ef5479a531add4f53f926041d13d9333d4683f6a4c6857fe7ad41aa',
  'requirements': {'C3': 1,
                   'DA': 1,
                   'DK': 1,
                   'H2': 1,
                   'H4': 1,
                   'HK': 1,
                   'S3': 1,
                   'S5': 1,
                   'S6': 1,
                   'S7': 1,
                   'S8': 1,
                   'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'H4', 'target_base': 'S6', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DA', 'type': 'play'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f90027b89d8beaa36f86388f1540a49c0f0dcb3e93f53a6952a59b5109d9f6a7',
  'requirements': {'C8': 1, 'H4': 1, 'H5': 1, 'S2': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'S3', 'mode': 'split', 'target_base': 'S9', 'target_own': False, 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'type': 'play'},
            {'base': 'H5', 'mode': 'spear', 'target_base': 'S9', 'target_own': True, 'type': 'play'},
            {'base': 'S9', 'cost_count': 1, 'mode': 'builtin', 'type': 'play'},
            {'base': 'S9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'C8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f937e6ae44b32569276c68c6f546aae58b9c2c1c935147008dad6fab40dc1d8e',
  'requirements': {'C3': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'}],
  'uses': 2,
  'wins': 2},
 {'fingerprint': 'f989d2cec3f46f5654da5242efb958036ef4c1c68ef104c5f713999c899ba827',
  'requirements': {'DK': 1, 'H3': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'H3', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'HK', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'f9a6bcc8661751dfbc1112eb23ecf8b5b4e6eb41b43ca50b2d3f4e395aae6928',
  'requirements': {'CQ': 1, 'D3': 1, 'DQ': 1, 'S3': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'type': 'set'},
            {'base': 'D3', 'type': 'set'},
            {'base': 'S3', 'mode': 'split', 'target_base': 'H10', 'target_own': False, 'type': 'play'},
            {'base': 'DQ', 'result': 'C10', 'type': 'play'},
            {'base': 'CQ', 'suit': 'D', 'target_base': 'C10', 'target_own': True, 'type': 'play'},
            {'base': 'D3', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fa4f053818498b5e398c5599e5748824155652ef026ccb9238957e4284755a58',
  'requirements': {'C3': 1, 'DK': 1, 'H2': 1, 'HK': 1, 'S3': 1, 'S5': 1, 'S6': 1, 'S7': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'HK', 'target_base': 'HQ', 'target_own': False, 'type': 'play'},
            {'base': 'DK', 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'S10', 'type': 'attack'},
            {'base': 'C3', 'mode': 'split', 'target_base': 'S10', 'target_own': True, 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S7', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fab93cbd8f1828bf35f42c6ff534a279803d605dafd6d41365a24ac12db3a046',
  'requirements': {'H2': 1, 'H4': 1, 'H5': 1, 'HK': 1, 'S2': 1, 'S3': 1, 'S5': 1, 'S8': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'H4', 'target_own': True, 'type': 'play'},
            {'base': 'H4', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'SA', 'type': 'play'},
            {'arrival': 'front', 'base': 'S3', 'result': 'S10', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S10', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fb95d98ca5d0ad7e0a9112783b54dc3542156a16793b159413948d84f06e8caa',
  'requirements': {'HK': 1, 'S5': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'}, {'base': 'HK', 'type': 'play'}, {'base': 'S5', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fc2bc905917d59bbe960a3d9ab23ab446f4418c9997fe956156415e07704c8a7',
  'requirements': {'C5': 1, 'D5': 1, 'H5': 1, 'H7': 1, 'S5': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'D5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'C5', 'cost_count': 1, 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'S8', 'type': 'attack'},
            {'base': 'H7', 'type': 'attack'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fe3d49a19b4ce22d09e6556850bd5a95746d1c707e49cd730261c9881dea123a',
  'requirements': {'CQ': 1, 'D3': 1, 'H2': 1, 'H9': 1, 'S2': 1, 'SQ': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'CQ', 'category': 'special', 'target_base': 'SQ', 'target_own': True, 'type': 'play'},
            {'base': 'H2', 'type': 'play'},
            {'base': 'SQ', 'type': 'play'},
            {'base': 'C6', 'type': 'summon'},
            {'base': 'H9', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'D3', 'type': 'play'},
            {'base': 'S2', 'cost_count': 2, 'target_base': 'C3', 'target_own': True, 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'fea01749cecc7dc4ca907be8bd8e7ac2e8752e29af42d6386383505751958423',
  'requirements': {'H2': 1, 'H5': 1, 'HK': 1, 'S8': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'H5', 'mode': 'spear', 'target_base': 'S8', 'target_own': True, 'type': 'play'},
            {'base': 'S8', 'target_base': 'C10', 'target_own': False, 'type': 'attack'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'H2', 'type': 'play'}],
  'uses': 1,
  'wins': 1},
 {'fingerprint': 'ff73cf73463dfc2df0947c0ee90bae4a209d32420e62a63f24c1a1f4ff7664f4',
  'requirements': {'DK': 1, 'HK': 1, 'S5': 1, 'S6': 1, 'SA': 1},
  'source': 'authored_reference',
  'steps': [{'base': 'SA', 'type': 'play'},
            {'base': 'HK', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S5', 'type': 'play'},
            {'base': 'S6', 'type': 'attack'},
            {'base': 'DK', 'type': 'play'}],
  'uses': 1,
  'wins': 1}]
