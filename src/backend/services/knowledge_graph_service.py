"""
知识图谱查询服务
提供 Neo4j 图数据库的查询接口
"""

from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from ..models.db.financial_models import KnowledgeGraphEntity


class KnowledgeGraphService:
    """知识图谱查询服务"""
    
    def __init__(self, db_session: Session, neo4j_driver=None):
        self.db = db_session
        self.neo4j_driver = neo4j_driver
    
    def get_entity_by_name(self, entity_name: str) -> Optional[Dict[str, Any]]:
        """
        根据名称查询实体
        
        Args:
            entity_name: 实体名称
            
        Returns:
            实体信息字典，或 None
        """
        entity = self.db.query(KnowledgeGraphEntity).filter(
            KnowledgeGraphEntity.entity_name == entity_name
        ).first()
        
        if not entity:
            return None
        
        return self._entity_to_dict(entity)
    
    def search_entities(
        self, 
        keyword: str, 
        entity_type: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        搜索实体
        
        Args:
            keyword: 搜索关键词
            entity_type: 实体类型过滤（可选）
            limit: 返回数量限制
            
        Returns:
            实体列表
        """
        query = self.db.query(KnowledgeGraphEntity).filter(
            KnowledgeGraphEntity.entity_name.ilike(f'%{keyword}%')
        )
        
        if entity_type:
            query = query.filter(KnowledgeGraphEntity.entity_type == entity_type)
        
        entities = query.limit(limit).all()
        
        return [self._entity_to_dict(e) for e in entities]
    
    def get_company_related_entities(
        self, 
        stock_code: str,
        relationship_types: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """
        获取公司相关的实体和关系
        
        Args:
            stock_code: 股票代码
            relationship_types: 关系类型过滤（可选），如 ['SUPPLIER', 'COMPETITOR']
            
        Returns:
            包含节点和边的图谱数据
        """
        if not self.neo4j_driver:
            print(f"⚠️  Neo4j 未连接，无法查询公司关系图谱: stock_code={stock_code}")
            return {'nodes': [], 'edges': []}
        
        try:
            with self.neo4j_driver.session() as session:
                # 构建关系类型过滤条件
                rel_filter = ""
                if relationship_types:
                    rel_types = "|".join(relationship_types)
                    rel_filter = f":{rel_types}"
                
                query = f"""
                MATCH (c:Company {{stock_code: $code}})-[r{rel_filter}]-(n)
                RETURN c, type(r) as rel_type, properties(r) as rel_props, n, labels(n) as n_labels
                LIMIT 100
                """
                result = session.run(query, code=stock_code)
                
                nodes = []
                edges = []
                seen_nodes = set()
                
                for record in result:
                    # 添加目标节点
                    n = record["n"]
                    n_id = str(n.element_id)
                    if n_id not in seen_nodes:
                        seen_nodes.add(n_id)
                        nodes.append({
                            'id': n_id,
                            'name': dict(n).get('name', ''),
                            'type': record['n_labels'][0] if record['n_labels'] else 'Unknown',
                            'properties': dict(n),
                        })
                    
                    # 添加边
                    edges.append({
                        'source': stock_code,
                        'target': n_id,
                        'type': record['rel_type'],
                        'properties': record['rel_props'] or {},
                    })
                
                return {'nodes': nodes, 'edges': edges}
        except Exception as e:
            print(f"⚠️  Neo4j 查询失败: {e}")
            return {'nodes': [], 'edges': []}
    
    def find_competitors(self, stock_code: str) -> List[Dict[str, Any]]:
        """
        查找公司的竞争对手
        
        Args:
            stock_code: 股票代码
            
        Returns:
            竞争对手列表
        """
        if not self.neo4j_driver:
            print(f"⚠️  Neo4j 未连接，无法查询竞争对手: stock_code={stock_code}")
            return []
        
        try:
            with self.neo4j_driver.session() as session:
                query = """
                MATCH (c1:Company {stock_code: $code})-[:BELONGS_TO]->(i:Industry)<-[:BELONGS_TO]-(c2:Company)
                WHERE c1 <> c2
                RETURN c2.name as name, c2.stock_code as stock_code, i.name as industry
                LIMIT 20
                """
                result = session.run(query, code=stock_code)
                
                competitors = []
                for record in result:
                    competitors.append({
                        'company_name': record['name'],
                        'stock_code': record['stock_code'],
                        'relationship': 'COMPETITOR',
                        'description': f"同属{record['industry']}行业",
                    })
                return competitors
        except Exception as e:
            print(f"⚠️  Neo4j 查询失败: {e}")
            return []
    
    def find_supply_chain(
        self, 
        stock_code: str,
        direction: str = 'both'  # 'upstream', 'downstream', 'both'
    ) -> Dict[str, Any]:
        """
        查找供应链关系
        
        Args:
            stock_code: 股票代码
            direction: 方向（upstream=上游供应商, downstream=下游客户, both=双向）
            
        Returns:
            供应链图谱数据
        """
        if not self.neo4j_driver:
            print(f"⚠️  Neo4j 未连接，无法查询供应链: stock_code={stock_code}")
            return {'suppliers': [], 'customers': []}
        
        suppliers = []
        customers = []
        
        try:
            with self.neo4j_driver.session() as session:
                if direction in ('upstream', 'both'):
                    query = """
                    MATCH (s)-[:SUPPLIES_TO]->(c:Company {stock_code: $code})
                    RETURN s.name as name, s.stock_code as stock_code, 
                           labels(s) as labels
                    LIMIT 20
                    """
                    result = session.run(query, code=stock_code)
                    for record in result:
                        suppliers.append({
                            'company_name': record['name'],
                            'stock_code': record.get('stock_code', ''),
                            'type': record['labels'][0] if record['labels'] else 'Unknown',
                        })
                
                if direction in ('downstream', 'both'):
                    query = """
                    MATCH (c:Company {stock_code: $code})-[:SELLS_TO]->(cust)
                    RETURN cust.name as name, cust.stock_code as stock_code,
                           labels(cust) as labels
                    LIMIT 20
                    """
                    result = session.run(query, code=stock_code)
                    for record in result:
                        customers.append({
                            'company_name': record['name'],
                            'stock_code': record.get('stock_code', ''),
                            'type': record['labels'][0] if record['labels'] else 'Unknown',
                        })
        except Exception as e:
            print(f"⚠️  Neo4j 查询失败: {e}")
        
        return {'suppliers': suppliers, 'customers': customers}
    
    def find_industry_chain(
        self, 
        industry: str,
        depth: int = 2
    ) -> Dict[str, Any]:
        """
        查找产业链关系
        
        Args:
            industry: 行业名称
            depth: 查询深度（层级数）
            
        Returns:
            产业链图谱数据
        """
        if not self.neo4j_driver:
            print(f"⚠️  Neo4j 未连接，无法查询产业链: industry={industry}")
            return {'nodes': [], 'edges': [], 'paths': []}
        
        try:
            with self.neo4j_driver.session() as session:
                query = """
                MATCH path = (i:Industry {name: $industry})-[*1..%d]-(m)
                RETURN nodes(path) as path_nodes, relationships(path) as path_rels
                LIMIT 50
                """ % min(depth, 3)  # 限制最大深度为3以防止爆炸
                result = session.run(query, industry=industry)
                
                nodes = []
                edges = []
                seen_nodes = set()
                
                for record in result:
                    for node in record['path_nodes']:
                        n_id = str(node.element_id)
                        if n_id not in seen_nodes:
                            seen_nodes.add(n_id)
                            nodes.append({
                                'id': n_id,
                                'name': dict(node).get('name', ''),
                                'type': list(node.labels)[0] if node.labels else 'Unknown',
                                'properties': dict(node),
                            })
                    
                    for rel in record['path_rels']:
                        edges.append({
                            'source': str(rel.start_node.element_id),
                            'target': str(rel.end_node.element_id),
                            'type': rel.type,
                        })
                
                return {'nodes': nodes, 'edges': edges, 'paths': []}
        except Exception as e:
            print(f"⚠️  Neo4j 查询失败: {e}")
            return {'nodes': [], 'edges': [], 'paths': []}
    
    def get_entity_properties(self, neo4j_node_id: str) -> Optional[Dict[str, Any]]:
        """
        获取实体的详细属性
        
        Args:
            neo4j_node_id: Neo4j 节点ID
            
        Returns:
            实体属性字典
        """
        entity = self.db.query(KnowledgeGraphEntity).filter(
            KnowledgeGraphEntity.neo4j_node_id == neo4j_node_id
        ).first()
        
        if not entity:
            return None
        
        import json
        properties = json.loads(entity.properties) if entity.properties else {}
        
        return {
            'entity_name': entity.entity_name,
            'entity_type': entity.entity_type,
            'neo4j_node_id': entity.neo4j_node_id,
            'properties': properties,
        }
    
    def create_entity(
        self,
        entity_name: str,
        entity_type: str,
        properties: Dict[str, Any],
        neo4j_node_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        创建新实体
        
        Args:
            entity_name: 实体名称
            entity_type: 实体类型
            properties: 实体属性
            neo4j_node_id: Neo4j 节点ID（可选）
            
        Returns:
            创建的实体信息
        """
        import json
        
        entity = KnowledgeGraphEntity(
            entity_name=entity_name,
            entity_type=entity_type,
            properties=json.dumps(properties, ensure_ascii=False),
            neo4j_node_id=neo4j_node_id,
        )
        
        self.db.add(entity)
        self.db.commit()
        self.db.refresh(entity)
        
        # 同步创建 Neo4j 节点
        if self.neo4j_driver:
            try:
                with self.neo4j_driver.session() as session:
                    query = """
                    MERGE (n:%s {name: $name})
                    SET n += $props
                    """ % entity_type.replace(" ", "_")  # 防止注入
                    session.run(query, name=entity_name, props=properties)
            except Exception as e:
                print(f"⚠️  Neo4j 节点创建失败: {e}")
        
        return self._entity_to_dict(entity)
    
    # ==================== 辅助方法 ====================
    
    def _entity_to_dict(self, entity: KnowledgeGraphEntity) -> Dict[str, Any]:
        """将 ORM 对象转换为字典"""
        import json
        
        return {
            'id': entity.id,
            'entity_name': entity.entity_name,
            'entity_type': entity.entity_type,
            'neo4j_node_id': entity.neo4j_node_id,
            'properties': json.loads(entity.properties) if entity.properties else {},
            'created_at': str(entity.created_at) if entity.created_at else None,
            'updated_at': str(entity.updated_at) if entity.updated_at else None,
        }
