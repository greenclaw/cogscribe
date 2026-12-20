---
name: faker-seed-4417
description: "Test data generators call Faker with seed 4417 and locale en_GB, so generated customers are identical across machines."
metadata:
  node_type: memory
  type: reference
---

tests/factories.py seeds Faker with 4417 once per session and uses locale en_GB for names and addresses. The seed was picked after seed 1 generated a customer called 'Test Hartley' that collided with a real-looking sample in the docs. Changing the seed changes every generated customer and breaks tests that assert on a specific name, so treat it as part of the fixtures. If you need more variety, add a new factory function rather than drawing extra random values inside an existing one.
