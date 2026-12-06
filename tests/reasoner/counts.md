## [Big truck](https://example.org/t/ontology/BigTruck) SubClassOf [Nothing](http://www.w3.org/2002/07/owl#Nothing) ##

  - [Big truck](https://example.org/t/ontology/BigTruck) SubClassOf [Truck](https://example.org/t/ontology/Truck)
    - [Truck](https://example.org/t/ontology/Truck) SubClassOf [has wheel](https://example.org/t/ontology/hasWheel) max 2 [Vehicle](https://example.org/t/ontology/Vehicle)
  - [Big truck](https://example.org/t/ontology/BigTruck) SubClassOf [has wheel](https://example.org/t/ontology/hasWheel) min 4 [Vehicle](https://example.org/t/ontology/Vehicle)


## [Self-driving truck](https://example.org/t/ontology/SelfDriving) SubClassOf [Nothing](http://www.w3.org/2002/07/owl#Nothing) ##

  - [Self-driving truck](https://example.org/t/ontology/SelfDriving) SubClassOf [Truck](https://example.org/t/ontology/Truck)
    - [Truck](https://example.org/t/ontology/Truck) SubClassOf [has driver](https://example.org/t/ontology/hasDriver) only [Person](https://example.org/t/ontology/Person)
  - [Self-driving truck](https://example.org/t/ontology/SelfDriving) SubClassOf [has driver](https://example.org/t/ontology/hasDriver) some [Vehicle](https://example.org/t/ontology/Vehicle)
  - [Person](https://example.org/t/ontology/Person) DisjointWith [Vehicle](https://example.org/t/ontology/Vehicle)


## [Duo](https://example.org/t/ontology/Duo) SubClassOf [Nothing](http://www.w3.org/2002/07/owl#Nothing) ##

  - [Duo](https://example.org/t/ontology/Duo) EquivalentTo [Vehicle](https://example.org/t/ontology/Vehicle) and (not ([Truck](https://example.org/t/ontology/Truck)))
    - [Duo](https://example.org/t/ontology/Duo) SubClassOf [Truck](https://example.org/t/ontology/Truck)

# Axiom Impact 
## Axioms used 1 times
- [Duo](https://example.org/t/ontology/Duo) EquivalentTo [Vehicle](https://example.org/t/ontology/Vehicle) and (not ([Truck](https://example.org/t/ontology/Truck))) [ontology]
- [Big truck](https://example.org/t/ontology/BigTruck) SubClassOf [Truck](https://example.org/t/ontology/Truck) [ontology]
- [Big truck](https://example.org/t/ontology/BigTruck) SubClassOf [has wheel](https://example.org/t/ontology/hasWheel) min 4 [Vehicle](https://example.org/t/ontology/Vehicle) [ontology]
- [Duo](https://example.org/t/ontology/Duo) SubClassOf [Truck](https://example.org/t/ontology/Truck) [ontology]
- [Self-driving truck](https://example.org/t/ontology/SelfDriving) SubClassOf [Truck](https://example.org/t/ontology/Truck) [ontology]
- [Self-driving truck](https://example.org/t/ontology/SelfDriving) SubClassOf [has driver](https://example.org/t/ontology/hasDriver) some [Vehicle](https://example.org/t/ontology/Vehicle) [ontology]
- [Truck](https://example.org/t/ontology/Truck) SubClassOf [has driver](https://example.org/t/ontology/hasDriver) only [Person](https://example.org/t/ontology/Person) [ontology]
- [Truck](https://example.org/t/ontology/Truck) SubClassOf [has wheel](https://example.org/t/ontology/hasWheel) max 2 [Vehicle](https://example.org/t/ontology/Vehicle) [ontology]
- [Person](https://example.org/t/ontology/Person) DisjointWith [Vehicle](https://example.org/t/ontology/Vehicle) [ontology]



# Ontologies used: 
- ontology (https://example.org/t/ontology)
