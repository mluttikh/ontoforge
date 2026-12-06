## [Robot driver](https://example.org/t/ontology/RoboDriver) SubClassOf [Nothing](http://www.w3.org/2002/07/owl#Nothing) ##

  - [Robot driver](https://example.org/t/ontology/RoboDriver) SubClassOf [Truck](https://example.org/t/ontology/Truck)
    - [Truck](https://example.org/t/ontology/Truck) SubClassOf [Vehicle](https://example.org/t/ontology/Vehicle)
  - [Robot driver](https://example.org/t/ontology/RoboDriver) SubClassOf [Person](https://example.org/t/ontology/Person)
  - [Person](https://example.org/t/ontology/Person) DisjointWith [Vehicle](https://example.org/t/ontology/Vehicle)


## [Lorry](https://example.org/t/ontology/Lorry) SubClassOf [Nothing](http://www.w3.org/2002/07/owl#Nothing) ##

  - [Lorry](https://example.org/t/ontology/Lorry) SubClassOf [has driver](https://example.org/t/ontology/hasDriver) some [Truck](https://example.org/t/ontology/Truck)
    - [has driver](https://example.org/t/ontology/hasDriver) Range [Person](https://example.org/t/ontology/Person)
    - [Truck](https://example.org/t/ontology/Truck) SubClassOf [Vehicle](https://example.org/t/ontology/Vehicle)
  - [Person](https://example.org/t/ontology/Person) DisjointWith [Vehicle](https://example.org/t/ontology/Vehicle)

# Axiom Impact 
## Axioms used 2 times
- [Truck](https://example.org/t/ontology/Truck) SubClassOf [Vehicle](https://example.org/t/ontology/Vehicle) [ontology]
- [Person](https://example.org/t/ontology/Person) DisjointWith [Vehicle](https://example.org/t/ontology/Vehicle) [ontology]

## Axioms used 1 times
- [Lorry](https://example.org/t/ontology/Lorry) SubClassOf [has driver](https://example.org/t/ontology/hasDriver) some [Truck](https://example.org/t/ontology/Truck) [ontology]
- [Robot driver](https://example.org/t/ontology/RoboDriver) SubClassOf [Person](https://example.org/t/ontology/Person) [ontology]
- [Robot driver](https://example.org/t/ontology/RoboDriver) SubClassOf [Truck](https://example.org/t/ontology/Truck) [ontology]
- [has driver](https://example.org/t/ontology/hasDriver) Range [Person](https://example.org/t/ontology/Person) [ontology]



# Ontologies used: 
- ontology (https://example.org/t/ontology)
